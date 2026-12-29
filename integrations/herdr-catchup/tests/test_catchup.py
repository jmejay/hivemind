"""Tests for the Catch Up panel's log helper (mods/hm-catchup/catchup.py). Stdlib only, offline.

The judge is the catch-up command in section 7.9 of the guide (agent.md), taken from there and run as written:
whatever it calls pending, unread or without a result, the panel must too, and a result marked read in the panel
must be read to that command. Every log written here is in a throwaway folder.

HM_GUIDE=/path/to/agent.md takes the command from another copy of the guide. A guide from before there were cards does not
know `tell` and `decision` lines, so logs that have them are only compared when the guide does.
"""
from __future__ import annotations

import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

PANEL = Path(__file__).resolve().parents[1]
SRC = PANEL.parents[1]
HELPER = PANEL / "mods" / "hm-catchup" / "catchup.py"
GUIDE = Path(os.environ.get("HM_GUIDE") or SRC / "agent.md")
COMMAND = re.search(r"```sh\n(awk .+?)```", GUIDE.read_text(encoding="utf-8"), re.S).group(1)
CARDS = "tell" in COMMAND and "decision" in COMMAND
TODAY = datetime.date.today()
DAY = TODAY.isoformat()
EARLIER = (TODAY - datetime.timedelta(days=1)).isoformat()


def load():
    spec = importlib.util.spec_from_file_location("catchup", HELPER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["catchup"] = module
    with mock.patch.object(sys, "dont_write_bytecode", True):
        spec.loader.exec_module(module)
    return module


class Base(unittest.TestCase):
    logs = "docs/runs"

    def setUp(self):
        self.root = Path(os.path.realpath(tempfile.mkdtemp(prefix="hm")))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.project = self.root / "nettle"
        self.folder = self.project / self.logs
        self.folder.mkdir(parents=True)
        (self.root / "home").mkdir()
        self.env = {"HOME": str(self.root / "home"), "PATH": os.environ["PATH"], "TMPDIR": str(self.root)}

    def path(self, day: str = DAY) -> Path:
        return self.folder / f"worker-log-{day}.md"

    def log(self, day: str, *lines: str) -> None:
        with self.path(day).open("ab") as log:
            log.write("".join(line + "\n" for line in lines).encode())

    def files(self) -> dict[str, tuple[bytes, int]]:
        return {str(p.relative_to(self.project)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(self.project.rglob("*")) if p.is_file()}

    def command(self) -> list[str]:
        """What the guide's command prints, with the folder taken off each path."""
        done = subprocess.run(["sh", "-c", COMMAND.replace("docs/runs/", f"{self.logs}/" if self.logs else "")],
                              cwd=self.project, env=self.env, capture_output=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        prefix = f"{self.logs}/" if self.logs else ""
        return sorted(re.sub(r"  \[[^\[]*\]$", "", line) if CARDS else line  # the card, which the panel shows its own way
                      for line in (line.replace(f" {prefix}worker-log-", " worker-log-", 1) for line in done.stdout.decode(errors="replace").split("\n")[:-1]))

    def keys(self) -> list[str]:
        """PENDING J3 r1, UNREAD J3 r1, or NO RESULT J5, by the guide's command."""
        return sorted(re.match(r"(PENDING|UNREAD|NO RESULT) \S+: (J\d+(?: r\d+)?)", line).expand(r"\1 \2") for line in self.command())

    def run_helper(self, *args: str) -> tuple[int, dict]:
        done = subprocess.run(["python3", "-I", "-X", "utf8", str(HELPER), *args], env=self.env, cwd=self.root,
                              capture_output=True, timeout=60)
        self.assertEqual(done.stderr, b"", done.stderr.decode())
        self.assertEqual(done.stdout.count(b"\n"), 1)
        done.stdout.decode("ascii")  # whatever the locale of the window that asks
        return done.returncode, json.loads(done.stdout)

    def board(self, *args: str) -> dict:
        code, said = self.run_helper("list", *(args or ("--project", str(self.project))))
        self.assertEqual((code, said["ok"]), (0, True), said)
        return said

    def refused(self, *args: str) -> str:
        code, said = self.run_helper(*args)
        self.assertEqual((code, said["ok"]), (1, False), said)
        return said["why"]

    def panel(self, said: dict | None = None) -> list[str]:
        """What the panel lists, in the words of the guide's command."""
        said = said or self.board()
        return sorted([f"PENDING {i['log']}: {i['line']}" for i in said["pending"]]
                      + [f"UNREAD {i['log']}: {i['line']}" for i in said["unread"]]
                      + [f"NO RESULT {i['log']}: {i['line']}" for i in said["missing"]])

    def listed(self) -> list[str]:
        """The same in short, PENDING J3 r1 or UNREAD J3 r1, and that the guide's command says so too, if it knows these lines."""
        panel = self.panel()
        if CARDS:
            self.assertEqual(panel, self.command())
        return sorted(re.match(r"(PENDING|UNREAD|NO RESULT) \S+: (J\d+(?: r\d+)?)", line).expand(r"\1 \2") for line in panel)

    def item(self, key: str) -> dict:
        said = self.board()
        return next(i for i in said["unread"] + said["pending"] if f"{i['job']} {i['rev']}" == key)

    def mark(self, key: str, seal: str | None = None) -> tuple[int, dict]:
        job, rev = key.split(" ")
        return self.run_helper("mark", "--project", str(self.project), "--job", job, "--rev", rev,
                               "--seal", seal or self.item(key)["seal"])


def result(key: str, what: str = "the lamps match the sheet", stage: str = "branch", needs: str = "nothing") -> str:
    return f"{key} result · stage: {stage} · what: {what} · see: docs/a.png · needs you: {needs} · next: join it to main"


class ListTest(Base):
    """The panel lists what the guide's command lists, and looking changes nothing."""

    def test_it_agrees_with_the_guides_command_at_every_step_of_the_worked_example(self):
        text = (SRC / "examples" / "what-finished.md").read_text(encoding="utf-8")
        steps = re.findall(r"`docs/runs/worker-log-([0-9-]+)\.md`:\n\n```text\n(.+?)```", text, re.S)
        self.assertGreaterEqual(len(steps), 5)
        seen = set()
        for day, lines in steps:
            self.log(day, *lines.splitlines())
            self.assertEqual(self.panel(), self.command())
            seen.update(line.split(" worker-log-")[0] for line in self.panel())
        self.assertEqual(seen, {"PENDING", "UNREAD", "NO RESULT"})

    def test_it_agrees_with_the_guides_command_on_logs_made_at_random(self):
        catchup = load()
        dice = random.Random(29)
        shapes = ["{j} {r} result · stage: branch · what: {w}", "{j} {r} result · what: {w}", "{j} {r} reported · 28 Dec",
                  "{j} {r} reported", '{j} {r} read · "read {j}" (the person, 28 Dec)', '{j} {r} read · "" (the person, 28 Dec)',
                  '{j} {r} read · "read {j}" (the root, 28 Dec)', '{j} {r} read - "read {j}" (the person, 28 Dec)',
                  '{j} {r} read · “read {j}” (the person, 28 Dec)', "{j} handoff · commit 1a2b3c4", "{j} closed · t4d removed",
                  "{j} no result · a review", "{j} dispatched · t4d", " {j} {r} result · indented", "- {j} {r} reported · a bullet",
                  "{j}  {r} result · two spaces", "{j}\t{r} reported · a tab", "{j} R1 result · x", "j3 {r} result · x", "{j}{r} result · x",
                  "J{w} {r} result · x", "{j} {r} result: x", "", "# {j} {r} result · x", "J٣ r1 result · another digit",
                  "{j} {r} result · x\r", "{j} {r} result · a\u2028{j} {r} reported · b", "{j} {r} reported · a\x0b{j} closed · b"]
        if CARDS:
            shapes += ["{j} {r} result · what: {w} · subject: Nettle · tell: history", "{j} {r} result · what: {w} · tell: ready", "{j} {r} tell · history",
                       "{j} {r} result · what: {w} · tell: history · more", "{j} {r} result · tell: ready · tell: history", "{j} {r} result · what: tell: history",
                       "{j} {r} tell · history · old", "{j} {r} tell · decide · one is open", "{j} {r} tell · History", "{j} {r} tell · history ", "{j} {r} tell ·",
                       "{j} {r} result · x · tell: history\r", "{j} subject · Nettle", "{j} decision · yes", "{j} decision · ", "{j} decision", "{j} decision ·",
                       "{j} {r} decision · yes", "{j}  decision · two spaces", "{j} {r} decisions · x"]
        # Every other log is about one job and has only lines that count: what hangs on their order hardly ever shows in the rest.
        count = ["{j} {r} result · what: {w}", "{j} {r} reported · x", "{j} {r} reported · x", '{j} {r} read · "read {j}" (the person, 28 Dec)']
        if CARDS:
            count += ["{j} {r} result · what: {w} · tell: history", "{j} {r} tell · issue · fog", "{j} {r} tell · history", "{j} decision · yes", "{j} {r} decision · yes"]
        for turn in range(400):
            with self.subTest(turn=turn):
                shutil.rmtree(self.folder)
                self.folder.mkdir()
                pick, jobs = (count, 1) if turn % 2 else (shapes, 3)
                for day in dice.sample(["2026-11-30", "2026-12-01", EARLIER, DAY], dice.randint(1, 3)):
                    self.log(day, *(dice.choice(pick).format(j=f"J{dice.randint(1, jobs)}", r=f"r{dice.randint(1, 2)}", w="lamps")
                                    for _ in range(dice.randint(0, 14))))
                self.assertEqual(self.panel(catchup.listing(self.project)), self.command())

    def test_each_row_says_the_job_revision_stage_summary_evidence_decision_and_next_step(self):
        self.log(EARLIER, "J3 r2 result · stage: branch (j3-lamps at 9f8e7d6, not merged) · what: the lamps match, in rain too"
                          " · see: docs/a.png · needs you: P4, drive it · next: join it to main")
        self.log(DAY, "J3 r2 reported · 28 Dec 09:12")
        said = self.board()
        self.assertEqual(said["project"], {"name": "nettle", "root": str(self.project), "logs": str(self.folder)})
        row = said["unread"][0]
        self.assertEqual({k: row[k] for k in ("job", "rev", "stage", "what", "see", "needs", "next")},
                         {"job": "J3", "rev": "r2", "stage": "branch (j3-lamps at 9f8e7d6, not merged)", "what": "the lamps match, in rain too",
                          "see": "docs/a.png", "needs": "P4, drive it", "next": "join it to main"})
        self.assertEqual((row["log"], row["posted"]), (self.path(EARLIER).name, self.path(DAY).name))

    def test_a_field_may_hold_the_separator_and_a_missing_field_is_said_to_be_missing(self):
        self.log(DAY, "J3 r1 result · stage: branch · what: lamps · and mirrors · also: horn · see: a.png", "J3 r1 reported · 28 Dec")
        row = self.board()["unread"][0]
        self.assertEqual((row["what"], row["see"], row["needs"], row["next"]), ("lamps · and mirrors · also: horn", "a.png", None, None))

    def test_looking_changes_nothing(self):
        self.log(DAY, result("J3 r1"), "J3 r1 reported · 28 Dec", result("J4 r1"))
        before = self.files()
        for _ in range(3):
            self.assertEqual(self.panel(), self.command())
        self.assertEqual(self.files(), before)

    def test_rows_come_in_the_order_the_log_has_them(self):
        self.log(EARLIER, result("J20 r1"), result("J3 r1"))
        self.log(DAY, result("J12 r1"), "J12 r1 reported · x", "J3 r1 reported · x", "J20 r1 reported · x")
        self.assertEqual([i["job"] for i in self.board()["unread"]], ["J20", "J3", "J12"])

    def test_a_long_list_is_cut_short_when_asked_and_still_counted_in_full(self):
        for n in range(1, 8):
            self.log(DAY, result(f"J{n} r1"), f"J{n} r1 reported · x")
        self.log(DAY, *(result(f"J{n} r1") for n in (8, 9, 10)), *(f"J{n} closed · t9a" for n in (11, 12, 13, 14)))
        said = self.board("--project", str(self.project), "--most", "2")
        self.assertEqual({name: [i["job"] for i in said[name]] for name in ("unread", "pending", "missing")},
                         {"unread": ["J1", "J2"], "pending": ["J8", "J9"], "missing": ["J11", "J12"]})
        self.assertEqual(said["counts"], {"unread": 7, "pending": 3, "missing": 4})
        self.assertEqual(self.board()["counts"], said["counts"])
        self.assertEqual(len(self.panel()), 14)  # and in full when not asked

    def test_what_has_been_read_is_named_so_that_a_row_on_screen_can_say_so(self):
        self.log(DAY, result("J3 r1"), "J3 r1 reported · x", 'J3 r1 read · "read J3" (the person, 28 Dec)', result("J4 r1"))
        self.assertEqual(self.board()["read"], ["J3 r1"])


class AnswerTest(Base):
    """`J3 decision · …` says what the person answered. It settles what they had been shown by then, and marks nothing read."""

    def posted(self, day: str, *keys: str) -> None:
        self.log(day, *(line for key in keys for line in (result(key), f"{key} reported · x")))

    def test_an_answer_takes_every_result_of_the_job_that_was_posted_by_then_off_the_list(self):
        self.posted(EARLIER, "J3 r1", "J3 r2", "J30 r1")
        self.log(DAY, "J3 decision · the person chose B · as drawn")
        self.assertEqual(self.listed(), ["UNREAD J30 r1"])
        self.assertEqual(self.board()["read"], [])  # they did not say that they read it

    def test_an_answer_before_the_result_or_before_it_was_posted_settles_nothing(self):
        self.log(EARLIER, "J3 decision · the old lamps stay", result("J3 r1"), "J3 decision · yes", "J3 r1 reported · x")
        self.assertEqual(self.listed(), ["UNREAD J3 r1"])

    def test_an_answer_to_one_result_leaves_the_others_open(self):
        self.posted(DAY, "J3 r1", "J3 r2")
        self.log(DAY, "J3 r2 decision · the second track")
        self.assertEqual(self.listed(), ["UNREAD J3 r1"])

    def test_a_later_result_of_the_job_asks_again(self):
        self.posted(DAY, "J3 r1")
        self.log(DAY, "J3 decision · yes")
        self.posted(DAY, "J3 r2")
        self.assertEqual(self.listed(), ["UNREAD J3 r2"])

    def test_a_line_that_is_no_answer_settles_nothing(self):
        self.posted(DAY, "J3 r1")
        self.log(DAY, "J3 decision", "J3 decision ·", "J30 decision · x", "J3  decision · x", "J3 decisions · x", "Decision · J3 r1", "J3 r9 decision · x")
        self.assertEqual(self.listed(), ["UNREAD J3 r1"])


class TellTest(Base):
    """`tell` says why the person is told of a result, or that it is history and they are not."""

    def test_history_is_neither_pending_nor_unread(self):
        self.log(DAY, result("J3 r1") + " · subject: Nettle · tell: history", result("J4 r1") + " · tell: history", "J4 r1 reported · x")
        self.assertEqual(self.listed(), [])
        self.assertEqual(self.board()["counts"], {"unread": 0, "pending": 0, "missing": 0})

    def test_every_other_word_and_a_word_nobody_knows_is_listed(self):
        for n, word in enumerate(("decide", "ready", "issue", "blocked", "maybe", "History", "history ", ""), 1):
            self.log(DAY, result(f"J{n} r1") + f" · tell: {word}", f"J{n} r1 reported · x")
        self.assertEqual(len(self.listed()), 8)

    def test_the_last_line_that_says_it_counts(self):
        self.log(DAY, result("J3 r1") + " · tell: ready", "J3 r1 reported · x", result("J3 r2") + " · tell: history")
        self.log(DAY, "J3 r1 tell · history · superseded by J3 r2", "J3 r2 tell · issue · the lamps vanish in fog")
        self.assertEqual(self.listed(), ["PENDING J3 r2"])
        self.log(DAY, "J3 r1 tell · decide · which one")
        self.assertEqual(self.listed(), ["PENDING J3 r2", "UNREAD J3 r1"])

    def test_said_after_an_answer_it_opens_the_result_again(self):
        self.log(DAY, result("J3 r1", needs="D1 and P2"), "J3 r1 reported · x", "J3 decision · D1 is yes")
        self.assertEqual(self.listed(), [])
        self.log(DAY, "J3 r1 tell · decide · P2 is still open")
        self.assertEqual(self.listed(), ["UNREAD J3 r1"])

    def test_said_after_it_was_read_it_is_listed_again_until_that_is_read_too(self):
        read = 'J3 r1 read · "read J3" (the person, x)'
        self.log(DAY, result("J3 r1") + " · tell: ready", "J3 r1 reported · x", read)
        self.assertEqual(self.listed(), [])
        self.log(DAY, "J3 r1 tell · history · superseded by J8 r1")
        self.assertEqual(self.listed(), [])  # that it is history is no news to somebody who read it
        self.log(DAY, "J3 r1 tell · issue · the lamps vanish in fog, found by J9")
        self.assertEqual(self.listed(), ["UNREAD J3 r1"])
        self.assertEqual(self.mark("J3 r1")[0], 0)
        self.assertEqual(self.listed(), [])

    def test_lines_about_a_question_by_its_number_are_passed_over(self):
        """A guided review writes them. A result is only answered by a `decision` line of its own."""
        self.log(DAY, result("J3 r1", needs="D26") + " · subject: Nettle · tell: decide", "J3 r1 reported · x")
        before = self.listed()
        self.log(DAY, "D26 asked · Nettle · which lamps · from: J3 r1", 'D26 decided · "the amber ones" (the person, x)', "D26 deferred · until J3 r1 is read", "D26 skipped · x",
                 "P7 asked · Nettle · drive it in rain · from: J3", 'P7 decided · "yes" (the person, x)', "D3 r1 read · \"read D3\" (the person, x)")
        self.assertEqual((before, self.listed()), (["UNREAD J3 r1"], ["UNREAD J3 r1"]))
        self.log(DAY, 'J3 r1 decision · "the amber ones" (the person, x)')
        self.assertEqual(self.listed(), [])

    def test_the_two_new_fields_are_no_part_of_the_next_step(self):
        self.log(DAY, result("J3 r1") + " · subject: Nettle · tell: ready", "J3 r1 reported · x")
        self.assertEqual(self.board()["unread"][0]["next"], "join it to main")


class ProjectTest(Base):
    """Which log is the project's: the current terminal's main checkout, or the folder that was named, and never a guess."""

    def git(self, *args: str, cwd: Path | None = None) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd or self.project,
                       env=self.env, check=True, capture_output=True, timeout=30)

    def repository(self) -> Path:
        """A project whose log is tracked, so that its worktree has an old copy of it."""
        self.log(DAY, result("J3 r1"))
        self.git("init", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-m", "start")
        self.git("worktree", "add", "-b", "j3", str(self.root / "worktrees" / "j3"))
        self.log(DAY, "J3 r1 reported · 28 Dec")
        return self.root / "worktrees" / "j3"

    def test_a_terminal_in_a_worktree_shows_the_main_checkouts_log_and_not_the_copy(self):
        tree = self.repository()
        (tree / "src").mkdir()
        for start in (tree, tree / "src", self.project, self.folder):
            said = self.board("--from", str(start))
            self.assertEqual((said["project"]["root"], len(said["unread"])), (str(self.project), 1), start)

    def test_a_git_environment_left_over_from_another_repository_does_not_lead_elsewhere(self):
        tree = self.repository()
        self.env["GIT_DIR"] = str(self.root / "elsewhere")
        self.assertEqual(self.board("--from", str(tree))["project"]["root"], str(self.project))

    def test_a_named_project_is_used_exactly_as_named(self):
        tree = self.repository()
        self.assertEqual(len(self.board("--project", str(tree))["pending"]), 1)  # the copy, because it was asked for
        said = self.board("--project", str(self.folder))  # the log folder itself, for a project that keeps it somewhere else
        self.assertEqual((said["project"]["name"], said["project"]["logs"], len(said["unread"])), ("nettle", str(self.folder), 1))

    def test_a_folder_that_is_no_repository_is_its_own_project(self):
        self.log(DAY, result("J3 r1"))
        self.assertEqual(len(self.board("--from", str(self.project))["pending"]), 1)

    def test_a_worker_in_another_repository_leads_to_the_log_of_the_terminal_that_started_it(self):
        self.log(DAY, result("J3 r1"))
        other = self.root / "bramble"
        other.mkdir()
        self.assertEqual(self.board("--from", str(other), "--from", str(self.project))["project"]["root"], str(self.project))
        (other / f"worker-log-{DAY}.md").write_text("J9 closed · t9a\n", encoding="utf-8")
        self.assertEqual(self.board("--from", str(other), "--from", str(self.project))["project"]["root"], str(other))  # its own comes first

    def test_a_first_folder_that_is_unclear_is_not_passed_over_for_the_next(self):
        self.log(DAY, result("J3 r1"))
        other = self.root / "bramble" / "docs" / "runs"
        other.mkdir(parents=True)
        for place in (other, self.root / "bramble"):
            (place / f"worker-log-{DAY}.md").write_text("J9 closed · t9a\n", encoding="utf-8")
        self.assertIn("two places", self.refused("list", "--from", str(self.root / "bramble"), "--from", str(self.project)))

    def test_when_no_folder_has_a_log_the_first_one_is_named(self):
        for name in ("bramble", "sorrel"):
            (self.root / name).mkdir()
        self.assertIn("No run log for bramble", self.refused("list", "--from", str(self.root / "bramble"), "--from", str(self.root / "sorrel")))

    def test_a_repository_without_a_main_checkout_is_not_guessed_at(self):
        self.repository()
        self.git("clone", "--bare", str(self.project), str(self.root / "bare.git"))
        self.git("worktree", "add", str(self.root / "from-bare"), "main", cwd=self.root / "bare.git")
        self.assertIn("main checkout", self.refused("list", "--from", str(self.root / "from-bare")))

    def test_no_log_is_said_plainly_with_where_it_was_looked_for(self):
        why = self.refused("list", "--project", str(self.project))
        for needed in ("No run log", "nettle", "docs/runs"):
            self.assertIn(needed, why)
        self.assertIn("is not a folder", self.refused("list", "--project", str(self.root / "nowhere")))

    def test_logs_in_both_places_are_not_chosen_between(self):
        self.log(DAY, result("J3 r1"), "J3 r1 reported · 28 Dec")
        shutil.copy(self.path(), self.project)
        for args in (("list", "--project", str(self.project)), ("list", "--from", str(self.project)),
                     ("mark", "--project", str(self.project), "--job", "J3", "--rev", "r1", "--seal", "0" * 64)):
            self.assertIn("two places", self.refused(*args))


class LogInTheProjectFolderTest(ListTest):
    """The same, for a project that keeps the log beside its README, as banger-rally does."""
    logs = ""

    def test_it_agrees_with_the_guides_command_on_logs_made_at_random(self):
        self.skipTest("the folder makes no difference to that one")

    def test_it_agrees_with_the_guides_command_at_every_step_of_the_worked_example(self):
        self.skipTest("the folder makes no difference to that one")


class MarkTest(Base):
    """A press writes one line, for exactly that result, and only for one the person was shown."""

    def setUp(self):
        super().setUp()
        self.log(EARLIER, result("J3 r1"), "J3 r1 reported · x")
        self.log(DAY, result("J3 r2"), "J3 r2 reported · x", result("J3 r3"), result("J15 r1", needs="D6, which track"), "J15 r1 reported · x",
                 "D6 asked · which track")

    def unchanged(self, before: dict) -> None:
        self.assertEqual(self.files(), before)

    def test_the_guides_command_sees_the_line_and_keeps_every_other_revision_unread(self):
        self.assertEqual(self.keys(), ["PENDING J3 r3", "UNREAD J15 r1", "UNREAD J3 r1", "UNREAD J3 r2"])
        before = self.files()
        code, said = self.mark("J15 r1")
        self.assertEqual((code, said["ok"]), (0, True), said)
        self.assertEqual(self.keys(), ["PENDING J3 r3", "UNREAD J3 r1", "UNREAD J3 r2"])
        added = self.path().read_bytes()[len(before["docs/runs/" + self.path().name][0]):].decode()
        self.assertRegex(added, r'\AJ15 r1 read · "I read it" \(the person, \d{1,2} [A-Z][a-z]{2} \d\d:\d\d via Herdr panel\)\n\Z')
        self.assertEqual((said["line"], said["log"]), (added.rstrip("\n"), self.path().name))
        self.assertEqual(self.mark("J3 r1")[0], 0)  # an earlier revision, on its own
        self.assertEqual(self.keys(), ["PENDING J3 r3", "UNREAD J3 r2"])
        self.assertEqual(self.panel(), self.command())

    def test_the_line_is_the_agreed_one_to_the_letter(self):
        catchup = load()
        moment = time.struct_time((2026, 12, 28, 23, 50, 7, 0, 362, 0))
        self.assertEqual(catchup.read_line("J15", "r1", moment), 'J15 r1 read · "I read it" (the person, 28 Dec 23:50 via Herdr panel)')
        self.assertEqual(catchup.read_line("J2", "r10", time.struct_time((2027, 1, 3, 9, 5, 0, 6, 3, 0))),
                         'J2 r10 read · "I read it" (the person, 3 Jan 09:05 via Herdr panel)')

    def test_everything_already_in_the_log_is_kept_byte_for_byte_and_only_the_newest_log_grows(self):
        before = self.files()
        self.assertEqual(self.mark("J3 r1")[0], 0)  # posted yesterday, read today
        after = self.files()
        old, new = f"docs/runs/{self.path(EARLIER).name}", f"docs/runs/{self.path().name}"
        self.assertEqual(sorted(after), sorted(before))
        self.assertEqual(after[old], before[old])
        self.assertTrue(after[new][0].startswith(before[new][0]))
        self.assertEqual(after[new][0].count(b"\n"), before[new][0].count(b"\n") + 1)

    def test_marking_read_decides_nothing_and_reports_nothing(self):
        self.mark("J15 r1")
        text = self.path().read_text(encoding="utf-8")
        self.assertEqual((text.count(" reported "), text.count("D6"), text.count("decided"), text.count("approved")), (2, 2, 0, 0))

    def test_a_result_that_was_not_posted_cannot_be_marked(self):
        before = self.files()
        code, said = self.mark("J3 r3")
        self.assertEqual((code, said["ok"]), (1, False))
        self.assertIn("not been posted", said["why"])
        self.unchanged(before)

    def test_the_same_result_is_marked_once(self):
        seal = self.item("J15 r1")["seal"]
        self.assertEqual(self.mark("J15 r1", seal)[0], 0)
        before = self.files()
        code, said = self.mark("J15 r1", seal)
        self.assertEqual((code, said["ok"]), (1, False))
        self.assertIn("already", said["why"])
        self.unchanged(before)

    def test_a_result_that_changed_after_it_was_shown_is_not_marked(self):
        seal = self.item("J15 r1")["seal"]
        self.path().write_text(self.path().read_text(encoding="utf-8").replace("J15 r1 result · stage: branch", "J15 r1 result · stage: live"),
                               encoding="utf-8")
        before = self.files()
        code, said = self.mark("J15 r1", seal)
        self.assertEqual(code, 1)
        self.assertIn("changed", said["why"])
        self.unchanged(before)
        self.assertEqual(self.mark("J15 r1")[0], 0)  # shown again, then pressed again

    def test_what_is_told_about_a_result_just_before_the_press_is_not_marked_with_it(self):
        seal = self.item("J15 r1")["seal"]
        self.log(DAY, "J15 r1 tell · issue · the lamps vanish in fog, found by J9")
        before = self.files()
        code, said = self.mark("J15 r1", seal)
        self.assertEqual((code, said["ok"]), (1, False))
        self.assertIn("changed", said["why"])
        self.unchanged(before)
        self.assertEqual(self.mark("J15 r1")[0], 0)  # shown again, then pressed again

    def test_what_is_told_about_a_result_that_was_read_can_be_marked_once(self):
        self.assertEqual(self.mark("J15 r1")[0], 0)
        self.log(DAY, "J15 r1 tell · issue · the lamps vanish in fog, found by J9")
        seal = load().Logs(self.folder).seal("J15 r1")
        self.assertEqual(self.mark("J15 r1", seal)[0], 0)
        self.assertEqual(self.path().read_text(encoding="utf-8").count("J15 r1 read · "), 2)
        before = self.files()
        self.assertIn("already", self.mark("J15 r1", seal)[1]["why"])
        self.unchanged(before)

    def test_that_a_result_is_history_is_no_news_to_somebody_who_read_it(self):
        self.assertEqual(self.mark("J15 r1")[0], 0)
        self.log(DAY, "J15 r1 tell · issue · fog", "J15 r1 tell · history · fixed in J16 r1")
        self.assertIn("already", self.mark("J15 r1", load().Logs(self.folder).seal("J15 r1"))[1]["why"])

    def test_a_later_result_that_arrives_before_the_press_is_not_touched(self):
        seal = self.item("J15 r1")["seal"]
        self.log(DAY, result("J15 r2"), "J15 r2 reported · x")
        self.assertEqual(self.mark("J15 r1", seal)[0], 0)
        self.assertEqual([k for k in self.keys() if "J15" in k], ["UNREAD J15 r2"])

    def test_a_result_written_twice_with_different_words_is_shown_and_not_marked(self):
        self.log(DAY, result("J15 r1", what="something else"))
        row = self.item("J15 r1")
        self.assertIn("more than once", row["hold"])
        before = self.files()
        self.assertIn("more than once", self.mark("J15 r1")[1]["why"])
        self.unchanged(before)
        self.assertIsNone(self.item("J3 r1")["hold"])  # the others are not held up
        self.assertEqual(self.mark("J3 r1")[0], 0)

    def test_the_same_line_twice_is_no_ambiguity(self):
        self.log(DAY, result("J15 r1", needs="D6, which track"))
        self.assertIsNone(self.item("J15 r1")["hold"])
        self.assertEqual(self.mark("J15 r1")[0], 0)

    def test_a_result_written_down_after_it_was_reported_can_be_marked(self):
        self.log(DAY, "J7 r1 reported · x", result("J7 r1"))  # what the guide tells a root to do with NO RESULT
        self.assertIn("UNREAD J7 r1", self.keys())
        self.assertEqual(self.mark("J7 r1")[0], 0)
        self.assertNotIn("UNREAD J7 r1", self.keys())

    def test_a_last_line_without_an_end_is_ended_first(self):
        with self.path().open("ab") as log:
            log.write("J9 dispatched · t9a".encode())
        self.assertEqual(self.mark("J15 r1")[0], 0)
        lines = self.path().read_text(encoding="utf-8").split("\n")
        self.assertEqual(lines[-3], "J9 dispatched · t9a")
        self.assertTrue(lines[-2].startswith("J15 r1 read · "))
        self.assertEqual(lines[-1], "")

    def test_only_a_job_and_a_revision_can_be_named(self):
        before = self.files()
        for job, rev in (("J15 r1 reported ·\nJ15", "r1"), ("J15\n", "r1"), ("J15", "r1\nJ3 r3 reported · x"), ("J١٥", "r1"), ("", "r1"),
                         ("J15; rm -rf .", "r1"), ("$(id)", "r1"), ("J15", "`id`")):
            done = subprocess.run(["python3", "-I", str(HELPER), "mark", "--project", str(self.project), "--job", job, "--rev", rev,
                                   "--seal", "0" * 64], env=self.env, capture_output=True, timeout=30)
            self.assertNotEqual(done.returncode, 0, (job, rev))
        self.unchanged(before)


class MarkSeveralTest(Base):
    """One press on a card marks the results it was shown with: all of them, or none."""

    def setUp(self):
        super().setUp()
        self.log(EARLIER, result("J3 r1"), "J3 r1 reported · x")
        self.log(DAY, result("J4 r1"), "J4 r1 reported · x", result("J3 r2"), "J3 r2 reported · x")

    def mark_all(self, *keys: str, **seals: str) -> tuple[int, dict]:
        return self.run_helper("mark", "--project", str(self.project), *(word for key in keys for word in (
            "--job", key.split(" ")[0], "--rev", key.split(" ")[1], "--seal", seals.get(key.replace(" ", "")) or self.item(key)["seal"])))

    def test_each_gets_its_own_line_and_the_one_that_was_not_shown_stays_unread(self):
        before = self.path().read_text(encoding="utf-8")
        code, said = self.mark_all("J3 r1", "J4 r1")
        self.assertEqual((code, said["ok"]), (0, True), said)
        added = self.path().read_text(encoding="utf-8")[len(before):]
        self.assertRegex(added, r'\AJ3 r1 read · "I read it" \(the person, [^)]+ via Herdr panel\)\nJ4 r1 read · "I read it" \(the person, [^)]+ via Herdr panel\)\n\Z')
        self.assertEqual(self.listed(), ["UNREAD J3 r2"])

    def test_when_one_of_them_cannot_be_marked_none_is(self):
        before = self.files()
        for keys, seals in ((("J3 r1", "J4 r1"), {"J4r1": "0" * 64}), (("J3 r1", "J4 r2"), {"J4r2": "0" * 64}), (("J9 r1", "J3 r1"), {"J9r1": "0" * 64})):
            code, said = self.mark_all(*keys, **seals)
            self.assertEqual((code, said["ok"]), (1, False), said)
            self.assertIn("J4" if "J4r1" in seals or "J4r2" in seals else "J9", said["why"])
        self.assertEqual(self.files(), before)

    def test_the_same_result_named_twice_gets_one_line(self):
        self.assertEqual(self.mark_all("J3 r1", "J3 r1")[0], 0)
        self.assertEqual(self.path().read_text(encoding="utf-8").count(" read · "), 1)

    def test_every_result_needs_its_own_seal(self):
        done = subprocess.run(["python3", "-I", "-X", "utf8", str(HELPER), "mark", "--project", str(self.project), "--job", "J3", "--rev", "r1", "--job", "J4",
                               "--rev", "r1", "--seal", self.item("J3 r1")["seal"]], env=self.env, capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(self.path().read_text(encoding="utf-8").count(" read · "), 0)


class FailClosedTest(Base):
    """When it is not certain which log is the last one, or whether a line would count, nothing is written."""

    def setUp(self):
        super().setUp()
        self.log(DAY, result("J3 r1"), "J3 r1 reported · x")

    def held(self, *needed: str) -> None:
        """Still listed, not markable, and the list says why before anything is pressed."""
        said, before = self.board(), self.files()
        self.assertEqual([i["job"] for i in said["unread"]], ["J3"])
        code, answer = self.mark("J3 r1")
        self.assertEqual(code, 1)
        for text in needed:
            self.assertIn(text, said["hold"])
            self.assertIn(text, answer["why"])
        self.assertEqual(self.files(), before)

    def test_a_log_without_a_date_in_its_name(self):
        for name in (f"worker-log-{DAY}-evening.md", "worker-log-old.md", "worker-log-2026-13-45.md", "worker-log-٢٠٢٦-12-28.md"):
            with self.subTest(name=name):
                (self.folder / name).write_text("J9 closed · t9a\n", encoding="utf-8")
                self.assertEqual(self.panel(), self.command())  # the command reads it too
                self.held("no date", name)
                (self.folder / name).unlink()
        self.assertIsNone(self.board()["hold"])

    def test_a_log_dated_after_today(self):
        self.log((TODAY + datetime.timedelta(days=1)).isoformat(), "J9 dispatched · t9a")
        self.held("after today")

    def test_a_newest_log_that_is_a_link_to_another_file(self):
        real = self.root / "real.md"
        self.path().rename(real)
        self.path().symlink_to(real)
        kept = real.read_bytes()
        self.held("a link")
        self.assertEqual(real.read_bytes(), kept)

    def test_a_log_that_is_not_text(self):
        with self.path().open("ab") as log:
            log.write(b"J9 dispatched \x00 t9a\n")
        said = self.board()
        self.assertIn("not plain text", said["hold"])
        self.assertEqual(self.mark("J3 r1")[0], 1)

    def test_a_log_that_may_not_be_written(self):
        self.path().chmod(0o444)
        self.addCleanup(self.path().chmod, 0o644)
        self.held("could not be written")

    def test_a_log_another_program_holds(self):
        catchup = load()
        seal, before = self.item("J3 r1")["seal"], self.files()
        with self.path().open("rb") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            with mock.patch.object(catchup, "WAIT", 0.2), self.assertRaisesRegex(catchup.Refused, "busy"):
                catchup.mark(self.project, "J3", "r1", seal)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.mark("J3 r1", seal)[0], 0)  # let go, and it can be pressed again

    def test_a_line_that_did_not_reach_the_log_is_not_called_saved(self):
        """An editor saves its older copy over the log in the moment after the line was written."""
        catchup = load()
        older = self.path().read_bytes()
        fsync = os.fsync

        def saved_over(fd):
            fsync(fd)
            self.path().write_bytes(older)

        with mock.patch.object(catchup.os, "fsync", saved_over), self.assertRaisesRegex(catchup.Refused, "not in the log"):
            catchup.mark(self.project, "J3", "r1", catchup.listing(self.project)["unread"][0]["seal"])
        self.assertEqual(self.keys(), ["UNREAD J3 r1"])
        # The same when an earlier line says that it was read, before there was something new about it.
        self.assertEqual(self.mark("J3 r1")[0], 0)
        self.log(DAY, "J3 r1 tell · issue · the lamps vanish in fog")
        older = self.path().read_bytes()
        with mock.patch.object(catchup.os, "fsync", saved_over), self.assertRaisesRegex(catchup.Refused, "not in the log"):
            catchup.mark(self.project, "J3", "r1", catchup.Logs(self.folder).seal("J3 r1"))

    def test_a_log_that_is_gone_by_the_time_of_the_press(self):
        catchup = load()
        seal = self.item("J3 r1")["seal"]
        found = catchup.log_folder(self.project)
        self.path().unlink()
        with mock.patch.object(catchup, "log_folder", return_value=found), self.assertRaisesRegex(catchup.Refused, "gone"):
            catchup.mark(self.project, "J3", "r1", seal)
        self.assertEqual(self.files(), {})

    def test_a_job_and_revision_nobody_wrote_down(self):
        self.assertIn("no result line", self.mark("J8 r1", "0" * 64)[1]["why"])


class TogetherTest(Base):
    """Other programs write to the same log at the same moment."""

    def start(self, key: str, seal: str) -> subprocess.Popen:
        job, rev = key.split(" ")
        return subprocess.Popen(["python3", "-I", "-X", "utf8", str(HELPER), "mark", "--project", str(self.project), "--job", job,
                                 "--rev", rev, "--seal", seal], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_many_presses_on_one_result_write_one_line(self):
        self.log(DAY, result("J3 r1"), "J3 r1 reported · x")
        seal = self.item("J3 r1")["seal"]
        presses = [self.start("J3 r1", seal) for _ in range(12)]
        said = [json.loads(p.communicate(timeout=60)[0]) for p in presses]
        self.assertEqual(sorted(s["ok"] for s in said), [False] * 11 + [True])
        self.assertTrue(all("already" in s["why"] for s in said if not s["ok"]), said)
        self.assertEqual(self.path().read_text(encoding="utf-8").count("J3 r1 read"), 1)

    def test_no_line_of_the_root_is_lost_or_broken_while_results_are_marked(self):
        for n in range(1, 13):
            self.log(DAY, result(f"J{n} r1"), f"J{n} r1 reported · x")
        seals = {f"{i['job']} {i['rev']}": i["seal"] for i in self.board()["unread"]}
        before = self.path().read_bytes()
        done, wrote = threading.Event(), []

        def root():
            while not done.is_set():
                line = f"J90 dispatched · line {len(wrote)}\n"
                with self.path().open("ab") as log:  # as `echo … >> log` does, and without asking for a lock
                    log.write(line.encode())
                wrote.append(line)
                time.sleep(0.002)

        writer = threading.Thread(target=root)
        writer.start()
        try:
            presses = [self.start(key, seal) for key, seal in seals.items()]
            said = [json.loads(p.communicate(timeout=60)[0]) for p in presses]
        finally:
            done.set()
            writer.join()
        self.assertTrue(all(s["ok"] for s in said), said)
        data = self.path().read_bytes()
        self.assertTrue(data.startswith(before))
        added = data[len(before):].decode().splitlines(keepends=True)
        self.assertEqual([line for line in added if line.startswith("J90")], wrote)
        self.assertGreater(len(wrote), 20)
        self.assertEqual(sorted(line.split(" read ")[0] for line in added if not line.startswith("J90")), sorted(seals))
        self.assertEqual(self.keys(), [])

    def test_what_was_written_while_a_press_waited_for_the_log_counts(self):
        shown = result("J3 r1")
        for name, added, why in (("read", 'J3 r1 read · "read J3" (the person, 28 Dec 10:20)', "already"),
                                 ("changed", result("J3 r1", stage="live"), "more than once")):
            with self.subTest(name):
                self.path().write_text(f"{shown}\nJ3 r1 reported · x\n", encoding="utf-8")
                seal = self.item("J3 r1")["seal"]
                with self.path().open("rb") as other:
                    fcntl.flock(other, fcntl.LOCK_EX)
                    press = self.start("J3 r1", seal)
                    time.sleep(0.6)
                    self.log(DAY, added)
                    before = self.files()
                said = json.loads(press.communicate(timeout=60)[0])
                self.assertFalse(said["ok"], said)
                self.assertIn(why, said["why"])
                self.assertEqual(self.files(), before)

    def test_a_log_replaced_while_waiting_for_it_gets_the_line_in_its_new_file(self):
        self.log(DAY, result("J3 r1"), "J3 r1 reported · x")
        seal = self.item("J3 r1")["seal"]
        with self.path().open("rb") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            press = self.start("J3 r1", seal)
            time.sleep(0.6)
            newer = self.root / "newer.md"
            newer.write_bytes(self.path().read_bytes() + "J9 dispatched · t9a\n".encode())
            os.replace(newer, self.path())  # how an editor or an agent saves a file
        said = json.loads(press.communicate(timeout=60)[0])
        self.assertTrue(said["ok"], said)
        lines = self.path().read_text(encoding="utf-8").splitlines()
        self.assertEqual((lines[-2], lines[-1].split(" · ")[0]), ("J9 dispatched · t9a", "J3 r1 read"))


class SealTest(Base):
    def test_the_seal_is_of_the_line_the_person_was_shown(self):
        line = result("J3 r1")
        self.log(DAY, line, "J3 r1 reported · x")
        self.assertEqual(self.item("J3 r1")["seal"], hashlib.sha256(line.encode()).hexdigest())


if __name__ == "__main__":
    unittest.main()
