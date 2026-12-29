"""Tests for the guided-review skill: its files in an install, the script that lists what is open, the worked example,
and how it is found. Stdlib only, offline, in throwaway folders and homes. No agent is started and nothing live is read.
"""
from __future__ import annotations

import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_hivemind import JME, SRC, Base, ResultsCase

SKILL = SRC / "skills" / "guided-review"
SCRIPT = SKILL / "outstanding.py"
PAGE = "docs/decisions.md"


class SkillFilesTest(Base):
    """A skill may bring files of its own. Only what its header names is installed, and only plain files of that folder."""

    def source(self, header: str = "files: tool.py") -> Path:
        """A copy of this folder with one more skill, `probe`, whose header has this line."""
        copy = self.box.root / "src"
        shutil.rmtree(copy, ignore_errors=True)
        shutil.copytree(SRC, copy)
        folder = copy / "skills" / "probe"
        folder.mkdir()
        (folder / "SKILL.md").write_text(f"---\nname: probe\ndescription: Use when probing.\nmetadata:\n  {header}\n---\n# Probe\n")
        (folder / "tool.py").write_text("print('probe')\n")
        return folder

    def install(self, folder: Path):
        return self.box.install("install", "--profile", "profiles/jme.conf", src=folder.parents[1])

    def test_the_guided_review_brings_its_script_and_leaves_nothing_behind(self):
        self.installed()
        folder = self.box.data / "skills" / "guided-review"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["SKILL.md", "outstanding.py"])
        for name in ("SKILL.md", "outstanding.py"):
            self.assertEqual((folder / name).read_bytes(), (SKILL / name).read_bytes(), name)
        checked = self.box.install("verify", "--skip-hc")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertIn("0 fault(s)", checked.stdout)
        self.assertEqual(self.box.install("uninstall").returncode, 0)
        self.assertEqual(list(self.box.files()), [".zshrc"])
        self.assertFalse(self.box.data.exists())

    def test_nothing_the_header_does_not_name_is_installed(self):
        folder = self.source()
        (self.box.home / "secret").write_text("not yours")
        (folder / "__pycache__").mkdir()
        (folder / "__pycache__" / "tool.cpython-39.pyc").write_bytes(b"\0")
        for stray in (".DS_Store", "tool.py~", "notes.md", "old_tool.py"):
            (folder / stray).write_text("stray")
        (folder / "secret").symlink_to(self.box.home / "secret")
        done = self.install(folder)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(p.name for p in (self.box.data / "skills" / "probe").rglob("*")), ["SKILL.md", "tool.py"])
        for skill in (self.box.data / "skills").iterdir():  # and the skills that name no file are what they were
            if skill.name not in ("probe", "guided-review"):
                self.assertEqual([p.name for p in skill.iterdir()], ["SKILL.md"], skill.name)

    def test_a_named_file_that_is_missing_a_link_or_elsewhere_stops_the_install(self):
        for name in ("gone.py", "link.py", "folder", "folder/tool.py", "../handoff/SKILL.md", "/etc/hosts", ".hidden"):
            with self.subTest(name):
                folder = self.source(f"files: tool.py, {name}")
                (folder / "folder").mkdir()
                (folder / "folder" / "tool.py").write_text("")
                (folder / ".hidden").write_text("")
                (folder / "link.py").symlink_to(folder / "tool.py")  # even to a file that may be installed
                done = self.install(folder)
                self.assertEqual(done.returncode, 1)
                self.assertIn(f"skills/probe/SKILL.md: its header names the file '{name}'", done.stderr)
                self.assertNotIn("Traceback", done.stderr)
                self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_a_skill_whose_folder_is_a_link_brings_no_files(self):
        folder = self.source()
        elsewhere = self.box.root / "elsewhere"
        folder.rename(elsewhere)
        folder.symlink_to(elsewhere)
        done = self.install(folder)
        self.assertEqual(done.returncode, 1)
        self.assertIn("its header names the file 'tool.py'", done.stderr)
        self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_a_file_the_header_no_longer_names_is_removed_by_the_next_install(self):
        folder = self.source()
        self.assertEqual(self.install(folder).returncode, 0)
        installed = self.box.data / "skills" / "probe" / "tool.py"
        self.assertTrue(installed.is_file())
        skill = folder / "SKILL.md"
        skill.write_text(skill.read_text().replace("metadata:\n  files: tool.py\n", ""))
        done = self.install(folder)
        self.assertIn(f"remove: {installed}", done.stdout)
        self.assertFalse(installed.exists())

    def test_a_file_edited_by_hand_is_reported_never_overwritten_and_never_removed(self):
        self.installed()
        script = self.box.data / "skills" / "guided-review" / "outstanding.py"
        script.write_text("# mine now\n")
        checked = self.box.install("verify", "--skip-hc")
        self.assertEqual(checked.returncode, 1)
        self.assertIn(f"changed since install: {script}", checked.stderr)
        again = self.box.install("install", "--profile", str(JME))
        self.assertEqual(again.returncode, 1)
        self.assertIn(f"conflict: {script}", again.stderr)
        self.assertIn(f"left in place (changed since install): {script}", self.box.install("uninstall").stdout)
        self.assertEqual(script.read_text(), "# mine now\n")


def said(words: str, when: str = "29 Dec 10:15", who: str = "the person") -> str:
    return f'"{words}" ({who}, {when})'


class Project:
    """A throwaway project with run logs, a decision list and handoffs, and the script run on them as a root runs it."""

    def __init__(self):
        self.folder = Path(os.path.realpath(tempfile.mkdtemp(prefix="gd")))

    def write(self, name: str, *lines: str) -> None:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as page:
            page.write("".join(line + "\n" for line in lines))

    def run(self, *args: str, script: Path = SCRIPT) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), *args], cwd=self.folder, capture_output=True, text=True,
                              timeout=60, env={"PATH": "/usr/bin:/bin", "HOME": str(self.folder), "PYTHONDONTWRITEBYTECODE": "1"})

    def contents(self) -> dict[str, bytes]:
        return {str(p.relative_to(self.folder)): p.read_bytes() for p in sorted(self.folder.rglob("*")) if p.is_file()}


class OutstandingCase(unittest.TestCase):
    today = "2026-12-30"

    def setUp(self):
        self.project = Project()
        self.addCleanup(shutil.rmtree, self.project.folder, ignore_errors=True)
        self.log("2026-12-26", "J1 dispatched · j1-start (t2a)")  # there is always a log, or the script refuses

    def log(self, date: str, *lines: str) -> None:
        self.project.write(f"docs/runs/worker-log-{date}.md", *lines)

    def page(self, *lines: str) -> None:
        self.project.write(PAGE, *lines)

    def result(self, key: str, needs: str, more: str = "", posted: bool = True, date: str = "2026-12-28") -> None:
        self.log(date, f"{key} result · stage: branch · what: a change · see: {key.split()[0].lower()}.png · needs you: {needs} · next: join it{more}")
        if posted:
            self.log(date, f"{key} reported · 28 Dec 17:40")

    def lines(self) -> list[str]:
        """What it prints with everything the project has, without the closing lines about what was read."""
        args = ["--logs", "docs/runs", "--today", self.today]
        args += ["--list", PAGE] if (self.project.folder / PAGE).is_file() else []
        args += ["--handoffs", "docs/handoffs"] if (self.project.folder / "docs" / "handoffs").is_dir() else []
        before = self.project.contents()
        done = self.project.run(*args)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.project.contents(), before)  # it only reads
        self.printed = done.stdout
        listed, _, self.closing = done.stdout.rpartition("\n\n")
        return listed.splitlines()

    def keys(self) -> list[str]:
        """OPEN D6, NOT LISTED J14 r1, CHECK J5: what each line is about, without its words."""
        found = [re.match(r"(LAST REVIEW|OPEN|LATER|NOT LISTED|CHECK) (J\d+ r\d+|J\d+ handoff [\w/]+|[DPJ]\d+|docs/runs/\S+)", line)
                 for line in self.lines()]
        self.assertTrue(all(found), self.printed)
        return [f"{m[1]} {m[2]}" for m in found]


class QuestionsInTheLogTest(OutstandingCase):
    """A question stays open until the person answers it. Here the project keeps the numbers in its run log."""
    where = "log"

    def ask(self, number: str = "D6", subject: str = "Music", question: str = "which of the two tracks", source: str = "J5 r1") -> None:
        if self.where == "list":
            self.page("## Decide", "", f"- **{number}** · {subject} · {question} · from: {source}")
        else:
            self.log("2026-12-28", f"{number} asked · {subject} · {question} · from: {source}")

    def say(self, line: str, number: str = "D6", date: str = "2026-12-29") -> None:
        if self.where == "list":
            self.page(f"  - {line}")
        else:
            self.log(date, f"{number} {line}")

    def test_only_the_persons_own_quoted_words_with_a_date_answer_it(self):
        self.ask()
        self.assertEqual(self.keys(), ["OPEN D6"])
        for words in ("decided · the person chose the second", 'decided · "the second"', "decided · " + said("the second", who="the root"),
                      "decided · " + said("the second", who="j5-music"), 'decided · "the second" (the person)',
                      "feedback · " + said("the second is nice"), "read · " + said("read D6"), "the brief says " + said("a quiet menu"),
                      "decided · as the brief says " + said("a quiet menu")):
            self.say(words)
            self.assertEqual(self.keys(), ["OPEN D6"], words)
        for words in ("decided · the person chose the second", "deferred · 29 Dec · Sam: “not before the lamps”"):
            self.say(words)  # it is shown as it stands, so that nobody asks what is only written wrongly
            self.assertIn(f'not in the form "their words" (the person, date): {words}', self.lines()[0])
        self.say("decided · " + said("the second, but quieter") + " · covers: putting it in on a branch · not: a release")
        self.assertEqual(self.keys(), [])

    def test_a_question_written_down_after_an_answer_is_not_answered_by_it(self):
        self.result("J5 r1", "which track")
        self.log("2026-12-28", "J5 r1 decision · " + said("the second"))
        self.ask("D8", question="its name", source="J5")
        self.assertEqual(self.keys(), ["OPEN D8"])

    def test_read_is_not_answered_and_not_posted_is_said_too(self):
        self.ask()
        self.result("J5 r1", "D6, which track", posted=False)
        self.assertIn("J5 r1 (not posted yet)", self.lines()[0])
        self.log("2026-12-28", "J5 r1 reported · 28 Dec 17:40")
        self.assertIn("J5 r1 (posted, not read)", self.lines()[0])
        self.log("2026-12-29", "J5 r1 read · " + said("I read it", "29 Dec 09:20 via the panel"))
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.assertIn("J5 r1 (read, not answered)", self.lines()[0])

    def test_one_question_asked_by_several_jobs_is_one_line_with_every_source(self):
        self.ask(source="J5 r1, J7 handoff 3")
        self.result("J5 r1", "D6, which track")
        self.result("J12 r1", "D6 is now between two")
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.assertIn("OPEN D6 [Music] which of the two tracks · from J5 r1 (posted, not read), J12 r1 (posted, not read), J7 handoff 3", self.lines()[0])

    def test_a_source_without_a_result_says_so_and_a_replaced_one_is_left_out(self):
        self.ask("P1", "Thistle", "judge its size", "J104")
        self.assertIn("from J104 (no result yet)", self.lines()[0])
        self.result("J68 r1", "judge the grip")
        self.result("J68 r2", "judge the grip, with more power")
        self.log("2026-12-28", "J68 r1 tell · history · superseded by J68 r2")
        self.ask("P2", "Thistle", "judge the grip", "J68 r1, J68 r2")
        self.assertIn("from J68 r2 (posted, not read)", self.lines()[1])
        self.assertNotIn("J68 r1", self.printed)

    def test_two_numbers_for_the_same_question_become_one_and_no_source_is_lost(self):
        self.ask()
        self.ask("D9", question="the menu track", source="J12 r1")
        self.result("J12 r1", "pick the track")
        self.assertEqual(self.keys(), ["OPEN D6", "OPEN D9"])
        self.say("same as D6", "D9")
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.assertIn("also D9", self.lines()[0])
        self.assertIn("J12 r1 (posted, not read)", self.lines()[0])
        self.ask("D10", question="how loud")
        self.say("same as D40", "D10")
        self.assertEqual(self.keys(), ["OPEN D6", "OPEN D10"])
        self.assertIn("same as D40", self.lines()[1])
        self.ask("D11", question="louder still")
        self.say("same as D12", "D11")
        self.ask("D12", question="much louder")
        self.say("same as D11", "D12")
        self.assertEqual(len([key for key in self.keys() if key in ("OPEN D11", "OPEN D12")]), 2)

    def test_skipped_is_still_open_and_says_when(self):
        self.ask()
        self.say("skipped · 29 Dec 10:20")
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.assertIn("skipped · 29 Dec 10:20", self.lines()[0])

    def test_deferred_needs_the_persons_words_and_comes_back_on_its_day(self):
        self.ask()
        self.say("deferred · back: 2027-01-04")  # nobody but the person may put a question off
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.say("deferred · " + said("after the weekend") + " · back: 2027-01-04")
        self.assertEqual(self.keys(), ["LATER D6"])
        self.assertIn("back: 2027-01-04", self.lines()[0])
        self.today = "2027-01-04"
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.today = "2026-12-30"
        self.say("deferred · " + said("when the lamps are done") + " · back: when J8 hands off")
        self.today = "2030-01-01"
        self.assertEqual(self.keys(), ["LATER D6"])  # not a day, so the root judges whether it has come
        self.assertIn("back: when J8 hands off", self.lines()[0])

    def test_what_cannot_be_asked_yet_is_listed_for_later_with_what_it_waits_for(self):
        self.ask()
        self.say("waits · J8's measurements")
        self.assertEqual(self.keys(), ["LATER D6"])
        self.assertIn("waits · J8's measurements", self.lines()[0])

    def test_an_answer_can_be_revisited_and_the_last_line_counts(self):
        self.ask()
        self.say("decided · " + said("the second"))
        self.assertEqual(self.keys(), [])
        self.say("reopened · " + said("go back to D6", "29 Dec 11:00"))
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.say("decided · " + said("the first after all", "29 Dec 11:05"))
        self.assertEqual(self.keys(), [])

    def test_a_playtest_closed_without_a_try_is_never_counted_as_tried(self):
        self.ask("P4", "Nettle", "drive the forest stage in rain")
        self.say("tried · " + said("drove it twice, they read well"), "P4")
        self.assertEqual(self.keys(), [])
        self.assertNotIn("without a try", self.closing)
        self.ask("P5", "Nettle", "drive it at night")
        self.say("decided · " + said("no need, I trust it"), "P5")
        self.assertEqual(self.keys(), [])
        self.assertIn("Closed without a try: P5.", self.closing)


class QuestionsInTheListTest(QuestionsInTheLogTest):
    """The same, in a project that keeps the numbers on a page of their own."""
    where = "list"

    def test_beside_its_question_on_the_page_the_answer_needs_no_word_before_it(self):
        self.page("## Decide", "- **D1** · Music · how loud · " + said("quieter"), "- **D2** · Music · which track", "  - *" + said("the second") + "*",
                  "- **D3** · Music · the menu track", "  - Answer: " + said("none"), "- **D4** · Music · the credits")
        self.assertEqual(self.keys(), ["OPEN D4"])

    def test_the_list_may_be_written_by_hand_in_a_plainer_way(self):
        self.page("# Decisions and playtests", "", "## Know", "", "- D1 is in the game.", "", "## Play/test", "", "1. **P1** Drive the forest in rain. From J3.",
                  "", "## Decide", "", "| Number | Question | Answer |", "|---|---|---|", "| D1 | Keep the amber band? | " + said("keep it") + " |",
                  "| D2 | The second stage's name | |", "", "### D3. Which engine", "", "Recommended: the older one.", "", "### D4. Which wheels", "",
                  said("the small ones"), "", "## Pending/excluded", "", "- D5: the credits, when the music is chosen", "- D6: the map · " + said("no map"))
        self.assertEqual(self.keys(), ["OPEN D2", "OPEN D3", "OPEN P1", "LATER D5"])


class GapTest(OutstandingCase):
    """What was asked and never got into the list, and where the records disagree."""

    def test_a_result_that_asks_without_a_number_is_named_until_the_list_names_it(self):
        self.result("J14 r1", "judge the sound at idle", " · subject: Kestrel · tell: ready")
        self.result("J15 r1", "nothing", " · subject: Kestrel · tell: history")
        self.result("J16 r1", "none yet")
        self.assertEqual(self.keys(), ["NOT LISTED J14 r1"])
        self.assertIn("NOT LISTED J14 r1 [Kestrel] judge the sound at idle · posted, not read · see: j14.png · docs/runs/worker-log-2026-12-28.md", self.lines()[0])
        self.log("2026-12-29", "J18 dispatched · j18-idle (t4k) · from: J14 r1")  # a job that builds on it asks nobody
        self.assertEqual(self.keys(), ["NOT LISTED J14 r1"])
        self.log("2026-12-29", "P7 asked · Kestrel · judge the sound at idle · from: J14 r1")
        self.assertEqual(self.keys(), ["OPEN P7"])
        self.result("J14 r2", "pick one of two loops", date="2026-12-29")  # a later question of the same job is not hidden by it
        self.assertEqual(self.keys(), ["OPEN P7", "NOT LISTED J14 r2"])
        self.log("2026-12-29", "Not asked · both loops are gone · from: J14 r2")
        self.assertEqual(self.keys(), ["OPEN P7"])

    def test_a_job_named_alone_covers_what_it_had_asked_by_then_and_nothing_later(self):
        self.result("J14 r1", "judge the sound at idle")
        self.result("J14 r2", "judge it at speed")
        self.log("2026-12-29", "P7 asked · Kestrel · judge the sound at idle and at speed · from: J14")
        self.assertEqual(self.keys(), ["OPEN P7"])
        self.result("J14 r3", "pick one of two loops", date="2026-12-29")
        self.assertEqual(self.keys(), ["OPEN P7", "NOT LISTED J14 r3"])

    def test_a_question_written_before_its_job_was_done_is_joined_by_the_first_result_that_asks(self):
        self.log("2026-12-28", "P1 asked · Thistle · judge its size · from: J104")
        self.result("J104 r1", "nothing", date="2026-12-29")
        self.assertIn("OPEN P1 [Thistle] judge its size · from J104", self.lines()[0])
        self.result("J104 r2", "drive both and compare", date="2026-12-29")
        self.assertEqual(self.keys(), ["OPEN P1"])
        self.assertIn("· from J104 r2 (posted, not read, it asks: drive both and compare) · see: j104.png", self.lines()[0])
        self.result("J104 r3", "pick a name", date="2026-12-29")  # what comes later is another question
        self.assertEqual(self.keys(), ["OPEN P1", "NOT LISTED J104 r3"])
        self.log("2026-12-29", "P1 tried · " + said("the small one"))
        self.assertEqual(self.keys(), ["NOT LISTED J104 r3", "CHECK J104 r2"])  # if it asked for more, it is not lost here
        self.log("2026-12-28", "P2 asked · Marlin · judge its colour · from: J105")
        self.result("J105 r1", "look at it in rain", date="2026-12-29")
        self.log("2026-12-29", "J104 r2 decision · " + said("the small one"), "J105 r1 decision · " + said("fine in rain"))
        self.assertEqual(self.keys(), ["NOT LISTED J104 r3", "CHECK P2"])  # answered there, so it is not asked again

    def test_a_result_that_comes_after_the_answer_is_a_new_question(self):
        self.log("2026-12-28", "D26 asked · Tools · shall we build it · from: J101", "D26 decided · " + said("yes"))
        self.result("J101 r1", "approve the rollout", date="2026-12-29")
        self.assertEqual(self.keys(), ["NOT LISTED J101 r1"])

    def test_a_question_logged_as_history_is_still_a_question(self):
        self.result("J60 r1", "approve the shape", " · subject: Kestrel · tell: history", posted=False)
        self.assertEqual(self.keys(), ["NOT LISTED J60 r1"])
        self.assertIn("approve the shape · logged as history · see:", self.lines()[0])
        self.log("2026-12-29", "D6 asked · Kestrel · its shape · from: J60 r1", "D6 decided · " + said("approved"))
        self.assertEqual(self.keys(), [])  # no card asks it, so the result needs no decision line of its own

    def test_a_replaced_question_goes_only_if_the_newer_result_asks_it(self):
        self.result("J3 r1", "approve the lamps")
        self.result("J8 r1", "approve the lamps, in rain too")
        self.log("2026-12-29", "J3 r1 tell · history · superseded by J8 r1")
        self.assertEqual(self.keys(), ["NOT LISTED J8 r1"])
        self.log("2026-12-29", "J8 r1 decision · " + said("yes, keep them"))
        self.assertEqual(self.keys(), [])  # the newer one was asked and answered
        self.result("J4 r1", "approve the wheels")
        self.result("J9 r1", "nothing")
        self.log("2026-12-29", "J4 r1 tell · history · superseded by J9 r1")
        self.assertEqual(self.keys(), ["CHECK J4 r1"])
        self.assertIn("approve the wheels", self.lines()[0])
        self.log("2026-12-29", "Not asked · the wheels were dropped · from: J4 r1")
        self.assertEqual(self.keys(), [])
        self.result("J6 r1", "D6, approve the seats")
        self.log("2026-12-29", "D6 asked · Kestrel · the seats", "J6 r1 tell · history · superseded by J9 r1")
        self.assertEqual(self.keys(), ["OPEN D6"])  # it is not lost: it has a number

    def test_a_number_that_a_result_names_and_nobody_wrote_down_is_found(self):
        self.result("J14 r1", "D9, which engine note", " · subject: Kestrel")
        self.assertEqual(self.keys(), ["NOT LISTED D9"])
        self.assertIn("named by J14 r1", self.lines()[0])
        self.result("J15 r1", "nothing new, D8 is still open", " · subject: Kestrel")
        self.assertEqual(self.keys(), ["NOT LISTED D8", "NOT LISTED D9"])

    def test_a_decision_that_a_job_waits_for_and_nobody_wrote_down_is_found(self):
        self.log("2026-12-28", "J9 subject · Kestrel", "J9 waits for J8 · decision: D7, which engine the Kestrel has (the person) · source: docs/engines/kestrel.md · needs: D7 answered",
                 "J10 waits for J9 · decision: none, unless the result is ambiguous (then the person) · source: docs/kestrel.png · needs: two answers")
        self.assertEqual(self.keys(), ["NOT LISTED D7"])
        self.assertIn("NOT LISTED D7 [Kestrel] J9 waits for J8 · decision: D7, which engine the Kestrel has (the person) · source: ", self.lines()[0])
        self.assertTrue(self.lines()[0].endswith(" · docs/runs/worker-log-2026-12-28.md:2"))
        self.log("2026-12-28", "J12 waits for J8 · decision: none · source: docs/engines/kestrel.md · needs: P3 driven")
        self.assertEqual(self.keys(), ["NOT LISTED D7", "NOT LISTED P3"])
        self.log("2026-12-28", "Not asked · P3 went with J8")
        self.result("J11 r1", "D7, which engine", " · subject: Kestrel")
        self.assertEqual(self.keys(), ["NOT LISTED D7"])  # once, however many name it
        self.log("2026-12-29", "D7 asked · Kestrel · which engine · from: J9, J11")
        self.assertEqual(self.keys(), ["OPEN D7"])

    def test_what_is_still_open_after_an_answer_comes_back(self):
        self.log("2026-12-28", "P1 asked · Nettle · drive it in rain · from: J3 r1", "P2 asked · Nettle · drive it at night · from: J3 r1")
        self.result("J3 r1", "P1 and P2, two drives")
        self.log("2026-12-29", "J3 r1 decision · " + said("good in rain"), "P1 tried · " + said("good in rain"))
        self.assertEqual(self.keys(), ["CHECK P2"])  # was that an answer to P2 as well?
        self.assertIn("CHECK P2: J3 r1, which asked it, has an answer since. Write it beside P2 too, or write that P2 is open: J3 r1 decision · \"good in rain\"", self.lines()[0])
        self.log("2026-12-29", "J3 r1 tell · decide · P2 is still open")
        self.assertEqual(self.keys(), ["OPEN P2"])
        self.log("2026-12-29", "J3 r1 decision · " + said("fine, join it"))
        self.assertEqual(self.keys(), ["CHECK P2"])
        self.log("2026-12-29", "P2 open · that was about joining it")  # or the same, said about the question
        self.assertEqual(self.keys(), ["OPEN P2"])

    def test_an_answer_to_one_of_two_results_that_asked_it_is_enough_to_look_again(self):
        self.log("2026-12-28", "D6 asked · Music · which track · from: J5 r1, J12 r1")
        self.result("J5 r1", "D6, which track")
        self.result("J12 r1", "D6 is now between two")
        self.log("2026-12-29", "J12 r1 decision · " + said("the second"))
        self.assertEqual(self.keys(), ["CHECK D6"])
        self.assertIn("CHECK D6: J12 r1, which asked it, has an answer since.", self.lines()[0])
        self.log("2026-12-29", "D6 deferred · " + said("next week") + " · back: next week")
        self.assertEqual(self.keys(), ["LATER D6"])
        self.log("2026-12-30", "J5 r1 decision · " + said("the second, now that I heard both"))
        self.assertEqual(self.keys(), ["CHECK D6"])  # also when it had been put off

    def test_a_later_tell_line_brings_a_result_back_and_says_what_is_open(self):
        self.result("J3 r1", "approve the lamps")
        self.log("2026-12-28", "J3 r1 read · " + said("read J3"))
        self.assertIn("approve the lamps · read, not answered", self.lines()[0])
        self.log("2026-12-29", "J3 r1 tell · issue · they flicker in fog")  # there is news in it, and it asks what it asked
        self.assertIn("NOT LISTED J3 r1 approve the lamps · posted, not read", self.lines()[0])
        self.log("2026-12-29", "J3 r1 tell · ready · a build is there")
        self.assertIn("NOT LISTED J3 r1 approve the lamps · a build is there · posted, not read", self.lines()[0])
        self.log("2026-12-29", "J3 r1 decision · " + said("yes, in clear weather"), "J3 r1 tell · decide · the fog is still open")
        self.assertIn("NOT LISTED J3 r1 the fog is still open · posted, not read", self.lines()[0])
        self.result("J4 r1", "nothing", " · tell: history", posted=False)
        self.assertEqual(self.keys(), ["NOT LISTED J3 r1"])
        self.log("2026-12-29", "J4 r1 tell · ready · drive it in rain")
        self.assertIn("NOT LISTED J4 r1 drive it in rain · not posted yet", self.lines()[1])

    def test_a_result_that_says_decide_asks_something_even_if_it_names_no_need(self):
        self.result("J14 r1", "nothing", " · subject: Kestrel · tell: decide")
        self.assertIn("NOT LISTED J14 r1 [Kestrel] a change · posted, not read", self.lines()[0])

    def test_an_answer_in_either_the_list_or_the_log_is_not_asked_again(self):
        self.page("- **D6** · Music · which track · from: J5 r1", "  - skipped · 28 Dec 18:00")
        self.result("J5 r1", "D6, which track")
        self.log("2026-12-29", "D6 decided · " + said("the second"))
        self.assertEqual(self.keys(), ["CHECK J5 r1"])  # the person's card still asks, as the result has no decision line
        self.assertIn("D6 is answered", self.lines()[0])
        self.log("2026-12-29", "J5 r1 decision · " + said("the second"))
        self.assertEqual(self.keys(), [])
        self.page("- **D7** · Music · how loud")
        self.log("2026-12-29", "D7 asked · Music · how loud", "D7 skipped · 29 Dec 11:00")
        self.assertEqual(self.keys(), ["OPEN D7"])
        self.page("  - decided · " + said("quieter"))
        self.assertEqual(self.keys(), [])
        self.page("  - reopened · " + said("go back to D7", "29 Dec 12:00"))
        self.assertEqual(self.keys(), ["OPEN D7"])

    def test_a_number_used_for_two_things_shows_both(self):
        self.log("2026-12-28", "D6 asked · Music · which track · from: J5 r1", "D6 asked · Nettle · which lamps · from: J3 r1")
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.assertIn("OPEN D6 [Nettle] which lamps · first asked as: Music · which track · ", self.lines()[0])
        self.page("- **D7** · Music · one", "- **D7** · Music · another")
        self.assertEqual(self.keys(), ["OPEN D7", "OPEN D6"])
        self.assertIn("OPEN D7 [Music] another · first asked as: Music · one", self.lines()[0])

    def test_a_blocked_worker_waits_for_the_person_until_its_job_goes_on(self):
        self.log("2026-12-28", "J3 subject · Nettle", "J3 blocked · asks to trust its worktree · asked the person 17:02", "J4 blocked · asks to delete art/old/",
                 "J5 blocked · asks for a font", "J6 blocked · asks to push", "D6 asked · Nettle · which lamps")
        self.assertEqual(self.keys(), ["OPEN J3", "OPEN D6", "OPEN J4", "OPEN J5", "OPEN J6"])
        self.assertIn("OPEN J3 [Nettle] blocked · asks to trust its worktree · asked the person 17:02 · docs/runs/worker-log-2026-12-28.md:2", self.lines()[0])
        self.log("2026-12-28", "J4 closed · t4e removed", "J5 r1 result · stage: branch · what: a menu · needs you: nothing", "J6 decision · " + said("no push"))
        self.assertEqual(self.keys(), ["OPEN J3", "OPEN D6", "OPEN J6", "CHECK J4"])  # answered is not resumed (7.10)
        self.log("2026-12-29", "J3 resumed · the person said yes", "J6 resumed · it stays on its branch", "J4 no result · stopped")
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.log("2026-12-29", "J3 blocked · asks to delete art/new/")
        self.assertEqual(self.keys(), ["OPEN J3", "OPEN D6"])

    def test_a_job_that_ended_without_a_result_is_named(self):
        self.log("2026-12-28", "J5 handoff · commit 5e6f7a8 · docs/research/music.md", "J5 closed · t4f removed")
        self.assertEqual(self.keys(), ["CHECK J5"])
        self.log("2026-12-29", "J5 no result · part of J3 r1")
        self.assertEqual(self.keys(), [])

    def test_the_closing_lines_say_what_was_read_and_what_was_not(self):
        self.log("2026-12-28", "J5 handoff · commit 5e6f7a8", "J5 r1 result · stage: branch · what: tracks · needs you: nothing", "J5 r1 reported · 28 Dec",
                 "J5 decision · the person liked the second", "D2 asked · Music · which", "D7 asked · Nettle · when")
        self.assertEqual(self.keys(), ["OPEN D2", "OPEN D7"])
        self.assertIn("2 open, 0 for later, 0 not in the list, 0 to check.", self.closing)
        self.assertIn("Read 2 logs (2026-12-26 to 2026-12-28).", self.closing)
        self.assertIn("No handoff was given, and the logs name 1, so what only a handoff asks is not here.", self.closing)
        self.assertIn('Answers in the log without "their words" (the person, date): J5.', self.closing)
        self.log("2026-12-28", "J5 decision · " + said("the second"), "Not asked · D1 was never used")
        self.assertIn("No record of: 1, 3-6.", self.closing)
        self.assertEqual(self.keys(), ["OPEN D2", "OPEN D7"])
        self.assertNotIn("Answers in the log without", self.closing)
        self.assertIn("No record of: 3-6.", self.closing)
        self.project.write("docs/handoffs/j9.md", "# J9 handoff", "## Decide", "Nothing.")
        self.page("## Know", "- **D3** and D4 are in the game.", "## Music", "- **D5** · Music · how loud")
        self.assertEqual(self.keys(), ["OPEN D2", "OPEN D5", "OPEN D7"])  # `Music` is not a part of Know
        self.assertIn("Read 2 logs (2026-12-26 to 2026-12-28), docs/decisions.md and 1 handoff.", self.closing)
        self.assertIn("Handoffs not read: J5.", self.closing)
        self.assertIn("No record of: 6.", self.closing)

    def test_decisions_and_playtests_may_be_counted_together_or_apart(self):
        self.log("2026-12-28", "D1 asked · Music · which", "P2 asked · Nettle · drive it", "D4 asked · Music · how loud")
        self.lines()
        self.assertIn("No record of: 3.", self.closing)
        self.log("2026-12-28", "P1 asked · Nettle · look at it", "P4 asked · Nettle · drive it at night")
        self.lines()
        self.assertIn("No record of: D2-3, P3.", self.closing)

    def test_the_last_review_is_the_first_line_so_that_a_new_session_can_go_on(self):
        self.log("2026-12-28", "D6 asked · Music · which track", "Guided review · stopped 28 Dec 18:40 · decided D4 · next: D6")
        self.log("2026-12-29", "Guided review · stopped 29 Dec 10:40 · skipped D6 · next: D7", "D7 asked · Music · how loud")
        self.assertEqual(self.keys(), ["LAST REVIEW docs/runs/worker-log-2026-12-29.md:", "OPEN D6", "OPEN D7"])
        self.assertIn("stopped 29 Dec 10:40 · skipped D6 · next: D7", self.lines()[0])

    def test_the_lines_of_one_card_stand_together(self):
        self.log("2026-12-28", "D6 asked · Music · which track", "P4 asked · Nettle · drive it in rain", "D8 asked · Nettle · which lamps")
        self.result("J12 r1", "one of the two tracks", " · subject: music · tell: decide")
        self.result("J20 r1", "a look")
        self.assertEqual(self.keys(), ["OPEN D6", "NOT LISTED J12 r1", "OPEN D8", "OPEN P4", "NOT LISTED J20 r1"])


class HandoffTest(OutstandingCase):
    """Each question of a worker's handoff is in the list, or is named."""

    def handoff(self, name: str, *lines: str) -> None:
        self.project.write(f"docs/handoffs/{name}", *lines)

    def test_each_numbered_question_is_named_until_the_list_names_it(self):
        self.log("2026-12-28", "J13 subject · Nettle")
        self.handoff("handoff-j13-nettle-boot.md", "# J13 handoff", "", "- **Result:** done.", "", "## For the person to try", "", "**Know**", "",
                     "1. The boot opens.", "", "**Play/test**", "", "2. Open it on the forest stage. It should not clip.", "", "**Decide**", "",
                     "3. Should the spare wheel show? I recommend yes.", "", "**Pending/excluded**", "", "4. The other cars.", "",
                     "- **Known gaps:** none.", "- **Seen on the way:**", "  1. The bonnet camera is high.")
        self.assertEqual(self.keys(), ["NOT LISTED J13 handoff 2", "NOT LISTED J13 handoff 3"])
        self.assertIn("NOT LISTED J13 handoff 3 [Nettle] Should the spare wheel show? I recommend yes. · Decide · docs/handoffs/handoff-j13-nettle-boot.md", self.lines()[1])
        self.result("J13 r1", "nothing")
        self.log("2026-12-28", "J13 r1 decision · " + said("yes, show it"))  # it may have answered 3, and that is for the root to say
        self.assertIn("· Decide · J13 r1 answered · docs/handoffs/", self.lines()[1])
        self.log("2026-12-29", "P8 asked · Nettle · open the boot · from: J13 handoff 2", "D9 asked · Nettle · the spare wheel · from: J13 handoff 3")
        self.assertEqual(self.keys(), ["OPEN D9", "OPEN P8"])

    def test_the_ways_workers_really_number_them(self):
        self.handoff("j65.md", "# J65 handoff", "### Play/test", "- **AF4. The Piranha.** Take a hairpin flat.", "- **AF5.** The other car.",
                     "### Decide", "- **TE1:** may a worker read the board?", "8) The size.", "- The colour, too.", "- 41 to 45. The bumps.")
        self.assertEqual(self.keys(), [f"NOT LISTED J65 handoff {n}" for n in ("AF4", "AF5", "TE1", "8", "Decide", "Decide")])
        self.assertIn("The Piranha. Take a hairpin flat.", self.lines()[0])
        self.assertIn("The colour, too.", self.lines()[4])  # it has no number, and it is still a question
        self.log("2026-12-29", "P8 asked · Cars · two drives · from: J65 handoff AF4, AF5 and TE1", "Not asked · too early · from: J65 handoff 8, Decide")
        self.assertEqual(self.keys(), ["OPEN P8"])
        self.handoff("j67.md", "# J67 handoff", "### Decide", "1. One?", "2. Two?")
        self.assertEqual(self.keys(), ["OPEN P8", "NOT LISTED J67 handoff 1", "NOT LISTED J67 handoff 2"])
        self.log("2026-12-29", "Not asked · the job was dropped · from: J67 handoff")  # the whole of it
        self.assertEqual(self.keys(), ["OPEN P8"])

    def test_the_sections_are_found_however_they_are_headed_and_end_where_the_next_part_starts(self):
        self.handoff("j20.md", "# J20 handoff", "## For the person to try", "1. **Know.** Two pages look different.", "2. **Play/test.** Open both in a small window.", "3. **Decide.**",
                     "   - Is the notice in the right place?", "4. **Pending-excluded.** The third page.", "", "**Built on:** J16's evidence.")
        self.handoff("j21.md", "# J21 handoff", "- **For the person to try:**", "  - **Decide**", "    1. Which of the two?", "- **Built on:** nothing from another job.", "- **Known gaps:** none.")
        self.assertEqual(self.keys(), ["NOT LISTED J20 handoff Play/test", "NOT LISTED J20 handoff Decide", "NOT LISTED J21 handoff 1"])
        self.assertIn("Is the notice in the right place?", self.lines()[1])

    def test_what_belongs_to_a_question_is_not_another_question(self):
        self.handoff("j66.md", "# J66 handoff", "## Decide", "Two things, both small:", "", "1. The size.", "   - small", "   - large, which I recommend",
                     "   It can be changed later.", "### More", "2. The name.", "## Checks run", "3. All green.")
        self.assertEqual(self.keys(), ["NOT LISTED J66 handoff 1", "NOT LISTED J66 handoff 2"])

    def test_a_question_without_a_number_is_named_by_its_section_and_nothing_is_no_question(self):
        self.handoff("j13-tier.md", "# Handoff", "**Know.** Nothing is in the game.", "**Play/test.** Nothing yet. Once there is a build, two drives.",
                     "**Decide.** TE1 to TE16 on the page, each with its choices.")
        self.assertEqual(self.keys(), ["NOT LISTED J13 handoff Decide"])
        self.assertIn("TE1 to TE16 on the page", self.lines()[0])
        self.page("- **D20** · Prices · the sixteen choices · from: J13 handoff Decide")
        self.assertEqual(self.keys(), ["OPEN D20"])

    def test_the_job_comes_from_the_first_line_the_name_or_the_folder_and_is_never_guessed(self):
        self.handoff("handoff-viewer-j41.md", "# Viewer", "**Decide**", "1. One?")
        self.handoff("handoff-j41-again.md", "# J42 · after J41", "**Decide**", "1. Two?")  # a branch's second job
        self.handoff("j43-orca/handoff.md", "# Orca", "**Decide**", "1. Three?")
        self.handoff("handoff-gallery.txt", "# Handoff: J44, the gallery", "**Decide**", "1. Four?")
        self.handoff("wheels.md", "# Wheels from J5's drawing", "**Decide**", "1. Whose is this?")
        self.assertEqual(self.keys(), [f"NOT LISTED J{n} handoff 1" for n in (41, 42, 43, 44)])
        self.assertIn("Read these yourself, their questions are not listed: docs/handoffs/wheels.md (no job ID).", self.closing)

    def test_in_a_folder_of_worktrees_only_the_handoffs_are_read(self):
        self.project.write("trees/j5-landing/handoff-j5-landing.md", "# J5 handoff", "## Decide", "1. Which headline?")
        self.project.write("trees/j5-landing/README.md", "# A landing page", "How to build it.")
        for hidden in (".cache/handoff-j7-old.md", "node_modules/kit/handoff-j8-kit.md"):
            self.project.write(f"trees/j5-landing/{hidden}", "# A handoff of something else", "## Decide", "1. Nobody asks this.")
        self.project.write("trees/j5-landing/docs/plan.md", "# Plan", "## Decide", "1. Not this job's question, and not a handoff.")
        for folder in ("trees", "trees/j5-landing"):
            done = self.project.run("--logs", "docs/runs", "--handoffs", folder)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            self.assertEqual(done.stdout.count("NOT LISTED"), 1, done.stdout)
            self.assertIn("NOT LISTED J5 handoff 1 Which headline?", done.stdout)
            self.assertNotIn("yourself", done.stdout)
            self.assertIn("and 1 handoff.", done.stdout)
        for tree in ("j5-landing", "j6-form", "j7-footer"):  # each worktree holds a copy of what is committed
            self.project.write(f"trees/{tree}/docs/handoff-old.md", "# The old site", "## Decide", "1. Keep the old address?")
        done = self.project.run("--logs", "docs/runs", "--handoffs", "trees", "trees/j6-form")
        self.assertIn("not listed: trees/j5-landing/docs/handoff-old.md (no job ID).", done.stdout)
        self.assertIn("and 2 handoffs.", done.stdout)

    def test_a_handoff_without_the_four_sections_is_said_to_be_unsorted(self):
        self.handoff("j44.md", "# J44 handoff", "Asked of the person and not answered: shall I add the other car?")
        self.assertEqual(self.keys(), [])
        self.assertIn("Read these yourself, their questions are not listed: J44 handoff (no Play/test or Decide).", self.closing)


class SkillTest(OutstandingCase):
    """What the skill tells the root to write is what the script reads, and what the script prints is what the skill explains."""
    text = (SKILL / "SKILL.md").read_text() if (SKILL / "SKILL.md").is_file() else ""

    def told(self, start: str) -> str:
        """The one line to write that the skill shows and that starts like this."""
        found = [code for code in re.findall(r"`([^`\n]+)`", self.text) if code.startswith(start)]
        self.assertEqual(len(set(found)), 1, (start, found))
        return found[0]

    def test_each_line_it_says_to_write_does_what_it_says(self):
        self.log("2026-12-28", "D6 asked · Music · which track · from: J5 r1")
        self.result("J5 r1", "D6, which track")
        self.log("2026-12-29", self.told("D6 skipped"))
        self.assertEqual(self.keys(), ["OPEN D6"])
        self.log("2026-12-29", self.told("D6 deferred"))
        self.assertEqual(self.keys(), ["LATER D6"])
        self.log("2026-12-29", self.told("D6 decided"))
        self.assertEqual(self.keys(), ["CHECK J5 r1"])  # its card keeps asking
        self.log("2026-12-29", self.told("J5 r1 decision"))
        self.assertEqual(self.keys(), [])
        self.log("2026-12-29", "D7 asked · Music · how loud · from: J5 r1", self.told("J5 r1 tell"))
        self.assertEqual(self.keys(), ["OPEN D7"])
        self.log("2026-12-29", "D4 decided · " + said("no"), self.told("D4 reopened"), "P4 asked · Nettle · drive it", self.told("P4 tried"),
                 "P1 asked · Thistle · judge its size", self.told("P1 waits"))
        self.assertEqual(self.keys(), ["OPEN D7", "LATER P1", "OPEN D4"])
        self.assertNotIn("without a try", self.closing)
        self.log("2026-12-29", "J3 blocked · asks to push")
        self.assertEqual(self.keys(), ["OPEN D7", "LATER P1", "OPEN J3", "OPEN D4"])
        self.log("2026-12-29", self.told("J3 resumed"))
        self.log("2026-12-29", self.told("P1 open"), self.told("Guided review"))
        self.assertEqual(self.keys(), ["LAST REVIEW docs/runs/worker-log-2026-12-29.md:", "OPEN D7", "OPEN P1", "OPEN D4"])

    def test_each_line_for_what_is_not_listed_takes_it_off_that_list_and_changes_nothing_else(self):
        self.project.write("docs/handoffs/j14.md", "# J14 handoff", "## Decide", "3. In rain?", "4. In fog?")
        self.result("J14 r1", "drive it")
        self.result("J3 r1", "approve the lamps")
        self.result("J8 r1", "approve the lamps, in rain too")
        self.log("2026-12-28", "D6 decided · " + said("the second"))
        self.assertEqual(self.keys(), [f"NOT LISTED {n}" for n in ("J3 r1", "J8 r1", "J14 r1", "J14 handoff 3", "J14 handoff 4")])
        self.log("2026-12-29", self.told("D6 also"), self.told("Not asked · why"), self.told("J3 r1 tell"))
        self.assertEqual(self.keys(), ["NOT LISTED J8 r1", "NOT LISTED J14 handoff 3", "CHECK J14 r1"])  # D6 stays answered
        self.log("2026-12-29", self.told("P7 asked"), "D9 asked · Nettle · the same", self.told("D9 same"))
        self.assertEqual(self.keys(), ["OPEN P7", "NOT LISTED J8 r1"])
        for job in ("J2", "J5"):
            self.project.write(f"docs/handoffs/{job.lower()}.md", f"# {job} handoff", "## Decide", "1. One?", "2. Two?")
        self.assertEqual(len(self.keys()), 6)
        self.log("2026-12-29", self.told("Not asked · it is"))  # an old project's handoffs, many at a time
        self.assertEqual(self.keys(), ["OPEN P7", "NOT LISTED J8 r1"])

    def test_every_word_the_script_prints_is_explained(self):
        printed = set(re.findall(r'"(OPEN|LATER|NOT LISTED)"', SCRIPT.read_text())) | set(re.findall(r'f"(CHECK) ', SCRIPT.read_text()))
        self.assertEqual(printed, {"OPEN", "LATER", "NOT LISTED", "CHECK"})
        self.assertEqual(set(re.findall(r"^   - `([A-Z ]+)` \w", self.text, re.M)), printed)
        self.assertIn('f"LAST REVIEW ', SCRIPT.read_text())
        self.assertIn("`LAST REVIEW`", self.text.split("## 5. ")[1])

    def test_an_answer_starts_what_it_covers_and_nothing_that_needs_a_yes_of_its_own(self):
        routing = (SRC / "routing.md").read_text()
        rule = next(line for line in routing.splitlines() if line.startswith("- **An answer in a review"))
        for text in (self.text, rule):
            for needed in ("the next trial or fix", "at once", "Merging, releasing, pushing, spending and deleting", "its own yes", "starts nothing"):
                self.assertIn(needed, text)
        self.assertIn("**Not clear enough to start anything:**", self.text)
        for page in (self.text, routing, (SRC / "agent.md").read_text(), (SRC / "README.md").read_text()):  # and no page says the opposite
            self.assertNotRegex(page, r"Nothing is dispatched from a review|It starts no work|is a decision, not a go|no job started meanwhile")

    def test_the_command_it_shows_runs_as_written(self):
        command = re.search(r"```sh\n\s*(python3 outstanding\.py .+)\n", self.text)[1].split()
        self.page("- **D6** · Music · which track")
        self.project.write("docs/handoffs/j9.md", "# J9 handoff", "## Decide", "Nothing.")
        done = self.project.run(*command[2:])
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("OPEN D6 [Music] which track", done.stdout)


class ExampleTest(unittest.TestCase):
    """The worked example is what really happens: its records go in as they stand, and the script prints what the page says."""
    page = SRC / "examples" / "guided-review.md"

    def setUp(self):
        self.text = self.page.read_text()
        # each block in the order of the page: a file and the lines that are added to it, or what the script prints
        self.blocks = re.findall(r"^(?:[^\n]*`(docs/\S+)`|[^\n]* prints(?: now)?):\n\n```text\n(.+?)```", self.text, re.S | re.M)
        self.assertEqual(len(self.blocks), self.text.count("```text\n"))
        self.person = re.findall(r'^The person: "(.+)"$', self.text, re.M)
        self.asked = [quote for quote in re.findall(r"(?:^>.*\n)+", self.text, re.M) if re.match(r"> \*\*[DP]\d+ · ", quote)]

    def test_the_script_prints_what_the_page_says_at_each_step(self):
        project, printed = Project(), 0
        self.addCleanup(shutil.rmtree, project.folder, ignore_errors=True)
        command = re.search(r"```sh\n(python3 \S+/outstanding\.py .+)\n", self.text)[1].split()
        for path, block in self.blocks:
            if path:
                project.write(path, *block.splitlines())
                continue
            done = project.run(*command[2:])
            self.assertEqual((done.returncode, done.stderr, done.stdout), (0, "", block))
            printed += 1
        self.assertGreaterEqual(printed, 4)  # the gaps, the list, what is left at the end of the day, and the next day
        self.assertEqual({word for _path, block in self.blocks for word in re.findall(r"^(NOT LISTED|OPEN|LATER|LAST REVIEW)", block, re.M)},
                         {"NOT LISTED", "OPEN", "LATER", "LAST REVIEW"})

    def test_what_is_written_as_the_persons_words_is_what_the_person_said(self):
        first_day, *later = [block for path, block in self.blocks if path and "worker-log" in path]
        quoted = re.findall(r'"(.+?)" \(the person, ', "".join(later))
        self.assertGreaterEqual(len(quoted), 6)
        self.assertEqual(set(quoted) - set(self.person), set())
        for word in ("decided", "tried", "skipped", "deferred", "reopened"):
            self.assertRegex("".join(later), rf"(?m)^[DP]\d+ {word} · ")
        self.assertRegex("".join(later), r"(?m)^[DP]\d+ decided · .+ · covers: .+ · not: ")

    def test_each_question_stands_alone_with_its_evidence_choices_and_scope(self):
        self.assertGreaterEqual(len(self.asked), 4)
        for quote in self.asked:
            number = re.match(r"> \*\*([DP]\d+) · ", quote)[1]
            self.assertEqual(len(re.findall(r"^> \*\*[DP]\d+ · ", quote, re.M)), 1)
            needed = ("**Where to go:**", "**What to try:**", "**What success feels like:**") if number[0] == "P" else ("**What there is:**", "**Choices:**", "**I recommend**")
            for part in (*needed, "**It does not cover**"):
                self.assertIn(part, quote, number)
            self.assertRegex(quote, r"\d of \d\. Asked by J\d+")
            after = self.text.split(quote)[1].lstrip()
            self.assertTrue(after.startswith("The person: "), after[:80])  # then it waits

    def test_the_whole_list_comes_first_in_the_four_sections_and_only_a_clear_answer_starts_a_job(self):
        sections = [self.text.index(f"> **{name}**") for name in ("Know", "Play/test", "Decide", "Pending/excluded")]
        self.assertEqual(sections, sorted(sections))
        self.assertLess(sections[-1], self.text.index(self.asked[0]))
        after = [part.split("\n> **")[0] for part in re.split(r'^The person: "', self.text, flags=re.M)[1:]]  # an answer, and all up to the next question
        started = [re.search(r'"(D\d+|P\d+) is answered, and that is the go', part) for part in after]
        for part, go in zip(after, started):
            covers = re.search(r"^([DP]\d+) (?:decided|tried) · .+ · covers: (.+?) · not: ", part, re.M)
            self.assertEqual(go and go[1], covers and covers[1], part)  # each answer that covers something, at once, and no other
            if covers and "to main" in covers[2]:  # a merge is never taken from a liking
                self.assertIn("join them", part.split('"')[0])
        self.assertGreaterEqual(len([go for go in started if go]), 3)
        self.assertGreaterEqual(started.count(None), 3)


class DiscoveryTest(Base):
    """A root finds the skill from the person's own words, and who links it has a command for it."""

    def test_the_routing_page_sends_the_persons_words_to_the_installed_skill(self):
        self.installed()
        table = (self.box.data / "routing.md").read_text().split("## 1. ")[1].split("\n## ")[0]
        rows = [line for line in table.splitlines() if line.startswith("| ") and "guided-review" in line]
        self.assertEqual(len(rows), 1)
        words, kind, does = rows[0].strip("| ").split(" | ")
        self.assertGreaterEqual(words.count('"'), 6)  # three ways to say it, at the least
        self.assertEqual(kind, "**Review**")
        self.assertIn("one at a time", does)
        self.assertIn("starts the trial or fix", does)
        self.assertTrue((self.box.data / re.search(r"`(skills/\S+)`", does)[1]).is_file())

    def test_everything_the_skill_points_at_is_there_after_an_install(self):
        self.installed()
        skill = self.box.data / "skills" / "guided-review" / "SKILL.md"
        text, home = skill.read_text(), skill.parents[2]  # "two folders up"
        for name in ("examples/guided-review.md", "routing.md"):
            self.assertIn(f"`{name}`", text)
            self.assertTrue((home / name).is_file(), name)
        for section in set(re.findall(r"\b7\.\d+\b", text)):
            self.assertIn(f"### {section} ", (home / "agent.md").read_text())
        project = Project()
        self.addCleanup(shutil.rmtree, project.folder, ignore_errors=True)
        project.write("docs/runs/worker-log-2026-12-28.md", "D6 asked · Music · which track")
        done = project.run("--logs", "docs/runs", script=skill.parent / "outstanding.py")
        self.assertIn("OPEN D6 [Music] which track", done.stdout)
        self.assertEqual(sorted(p.name for p in skill.parent.iterdir()), ["SKILL.md", "outstanding.py"])  # it leaves no cache there

    def test_the_header_is_one_that_claude_code_and_codex_both_take(self):
        header = (SKILL / "SKILL.md").read_text().split("---\n")[1]
        name, description = (re.search(rf"^{key}: (.+)$", header, re.M)[1] for key in ("name", "description"))
        self.assertEqual(name, SKILL.name)
        self.assertRegex(name, r"^[a-z][a-z0-9-]{0,63}$")
        self.assertTrue(description.startswith("Use when "))
        self.assertLess(len(description), 500)
        self.assertNotRegex(description, r": | #|[<>]")  # any of these would need quotes, or is not allowed

    def link(self) -> None:
        commands = re.search(r"/guided-review`.*?\n\n((?:    [^\n]*\n)+)", (SRC / "README.md").read_text(), re.S)[1]
        done = subprocess.run(["sh", "-c", commands], env=self.box.env, cwd=self.box.root, capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_the_links_in_the_readme_add_the_command_and_leave_the_persons_own_skills_alone(self):
        self.installed()
        mine = self.box.home / ".claude" / "skills" / "review" / "SKILL.md"
        mine.parent.mkdir(parents=True)
        mine.write_text("my own review")
        (self.box.home / ".codex").mkdir()
        for _ in range(2):  # said twice, it changes nothing
            self.link()
        for agent, names in ((".claude", ["guided-review", "review"]), (".codex", ["guided-review"])):
            skills = self.box.home / agent / "skills"
            self.assertEqual(sorted(p.name for p in skills.iterdir()), names)
            self.assertEqual((skills / "guided-review" / "SKILL.md").read_bytes(), (SKILL / "SKILL.md").read_bytes())
        self.assertEqual(sorted(p.name for p in (self.box.data / "skills" / "guided-review").iterdir()), ["SKILL.md", "outstanding.py"])
        self.assertEqual(mine.read_text(), "my own review")
        self.assertIn("0 fault(s)", self.box.install("verify", "--skip-hc").stdout)

    def test_the_links_lead_to_the_skill_where_the_installer_really_put_it(self):
        self.box.env.update(XDG_DATA_HOME=str(self.box.root / "dat"))
        self.installed()
        (self.box.home / ".claude").mkdir()
        self.link()
        link = self.box.home / ".claude" / "skills" / "guided-review"
        self.assertEqual(os.path.realpath(link), os.path.realpath(self.box.root / "dat" / "hivemind" / "skills" / "guided-review"))
        self.assertTrue((link / "SKILL.md").is_file())

    def test_the_links_never_replace_a_skill_of_that_name_and_make_no_folder_for_an_agent_that_is_not_there(self):
        self.installed()
        mine = self.box.home / ".claude" / "skills" / "guided-review" / "SKILL.md"
        mine.parent.mkdir(parents=True)
        mine.write_text("my own")
        self.link()
        self.assertEqual([p.name for p in mine.parent.iterdir()], ["SKILL.md"])
        self.assertEqual(mine.read_text(), "my own")
        self.assertFalse((self.box.home / ".codex").exists())


class RefusalTest(OutstandingCase):
    """An empty answer must mean that nothing is open, never that nothing was read."""

    def test_a_wrong_path_stops_it_and_prints_no_list(self):
        self.project.write("empty/notes.md", "nothing here")
        for args, complaint in ((["--logs", "docs/run"], "docs/run"), (["--logs", "empty"], "no worker-log-"), ([], "--logs"),
                                (["--logs", "docs/runs", "--list", "docs/decision.md"], "docs/decision.md"),
                                (["--logs", "docs/runs", "--handoffs", "docs/handoff"], "docs/handoff"),
                                (["--logs", "docs/runs", "--today", "tomorrow"], "tomorrow")):
            done = self.project.run(*args)
            self.assertNotEqual(done.returncode, 0, args)
            self.assertEqual(done.stdout, "", args)
            self.assertIn(complaint, done.stderr)
            self.assertNotIn("Traceback", done.stderr)

    def test_a_record_it_cannot_make_sense_of_is_named(self):
        self.page("# Decisions", "", "1. Which of the two tracks?", "2. How loud?")
        self.log("2026-12-27", "- J3: done, asked which lamps")
        self.assertEqual(self.lines(), [])
        self.assertIn("Read these yourself, their questions are not listed: docs/runs/worker-log-2026-12-27.md (no line it knows), docs/decisions.md (no D or P number).", self.closing)

    def test_a_line_of_the_list_that_belongs_to_no_number_is_named(self):
        self.page("# Decisions", "", "## Know", "- The boot opens.", "", "## Decide", "", "| Number | Question |", "|---|---|", "| D1 | Which track |", "", "- How loud?", "- **D2** · Music · the menu",
                  "  - Recommend: none", "", "## Pending/excluded", "- The other cars.")
        self.assertEqual(self.keys(), ["OPEN D2", "OPEN D1"])
        self.assertIn("Read these yourself, their questions are not listed: docs/decisions.md:12 (no number).", self.closing)

    def test_an_empty_list_has_nothing_to_read(self):
        self.page("# Decisions", "", "## Know", "", "## Play/test", "", "## Decide", "", "## Pending/excluded")
        self.assertEqual(self.lines(), [])
        self.assertNotIn("yourself", self.printed)

    def test_nothing_open_is_said_in_so_many_words(self):
        self.assertEqual(self.lines(), [])
        self.assertIn("0 open, 0 for later, 0 not in the list, 0 to check.", self.printed)


class SameAsTheGuideTest(ResultsCase):
    """What counts as posted, read and answered is the guide's to say. On logs made at random, the script agrees with its command."""

    def test_on_random_logs_the_script_and_the_guides_command_agree(self):
        dice, seen = random.Random(26), set()
        for round_ in range(3):
            by_job = {}
            for job in (f"J{n}" for n in range(1, 151)):
                key = lambda: f"{job} {dice.choice(('r1', 'r2'))}"
                by_job[job] = [dice.choice((
                    f"{key()} result · stage: branch · what: a thing · see: x.png · needs you: a look · next: join it",
                    f"{key()} result · stage: branch · what: a thing · see: x.png · needs you: a look · next: join it · subject: Nettle · tell: decide",
                    f"{key()} reported · 28 Dec 17:40", f"{key()} reported · 28 Dec 17:41", f"{key()} read · " + said("read it"), f"{key()} read · 28 Dec",
                    f"{key()} decision · " + said("yes"), f"{job} decision · yes", f"{job} handoff · commit 1a2b3c4", f"{job} closed · t4d removed",
                    f"{job} no result · a review", f"{job} subject · Gorse", f"{key()} tell · history")) for _ in range(dice.randrange(1, 9))]
            queue = [job for job, lines in by_job.items() for _ in lines]
            dice.shuffle(queue)
            left = {job: iter(lines) for job, lines in by_job.items()}
            lines = [next(left[job]) for job in queue]
            for old in self.runs.iterdir():
                old.unlink()
            self.log("2026-12-27", *lines[:len(lines) // 2])
            self.log("2026-12-28", *lines[len(lines) // 2:])
            done = subprocess.run([sys.executable, str(SCRIPT), "--logs", "docs/runs"], cwd=self.project, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            asked = dict(re.findall(r"^NOT LISTED (J\d+ r\d+) .+? · (not posted yet|posted, not read|read, not answered) ", done.stdout, re.M))
            guide = {kind: {f"J{key.split(' J')[1]}" for key in self.keys() if key.startswith(kind)} for kind in ("PENDING", "UNREAD", "NO RESULT")}
            for name in set(asked) | guide["PENDING"] | guide["UNREAD"]:
                expected = "not posted yet" if name in guide["PENDING"] else "posted, not read" if name in guide["UNREAD"] else "read, not answered"
                self.assertEqual(asked.get(name), expected, (name, by_job[name.split()[0]]))
                seen.add(expected)
            self.assertEqual(set(re.findall(r"^CHECK (J\d+(?: r\d+)?): ", done.stdout, re.M)), guide["NO RESULT"])
        self.assertEqual(len(seen), 3)  # each state came up


class OtherProjectTest(OutstandingCase):
    """Nothing in it knows about games, folders or file names of one project."""

    def test_a_website_with_its_own_folders_and_dates(self):
        self.project.write("notes/worker-log-2027-02-01.md", "J3 r1 result · stage: branch · what: a pager · see: preview/pager.html · needs you: D2, how results are paged · next: build it · subject: API · tell: decide",
                           "J3 r1 reported · 1 Feb 09:00", "J5 r1 result · stage: branch · what: a landing page · see: preview/home.html · needs you: try the form on a phone · next: join it · subject: Landing page · tell: ready")
        self.project.write("notes/choices.md", "# Choices", "- **D2** · API · how results are paged · from: J3 r1")
        self.project.write("trees/j5-landing/handoff.md", "# J5 handoff", "## Decide", "1. Which of two headlines?")
        done = self.project.run("--logs", "notes/worker-log-2027-02-01.md", "--list", "notes/choices.md", "--handoffs", "trees/j5-landing/handoff.md", "--today", "2027-02-02")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual([re.match(r"[A-Z ]+ [DJ]\d+(?: r\d| handoff \d)?", l)[0] for l in done.stdout.split("\n\n")[0].splitlines()],
                         ["OPEN D2", "NOT LISTED J5 r1", "NOT LISTED J5 handoff 1"])
        self.assertIn("Read 1 log (2027-02-01), notes/choices.md and 1 handoff.", done.stdout)


if __name__ == "__main__":
    unittest.main()
