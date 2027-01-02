"""Tests for the numbers of the lessons and the count of their uses. Stdlib only, offline.

The numbers are tried on copies of the source, the counting on a throwaway folder, and the helper's part as in
test_coordinator.py: the installed `bin/coordinator`, the real hc in a private session, and stand-in agents.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hivemind import SRC, Base  # noqa: E402
from test_coordinator import CoordinatorCase  # noqa: E402

sys.path.insert(0, str(SRC / "bin"))
import hm_jobs  # noqa: E402

FILES = [*(SRC / "lessons").glob("*.md"), *SRC.glob("packs/*/lessons/*.md")]


class NumbersTest(Base):
    def copy(self) -> Path:
        copy = Path(tempfile.mkdtemp(dir=self.box.root)) / "src"
        shutil.copytree(SRC, copy)
        return copy

    def stopped(self, copy: Path, needed: str) -> None:
        done = self.box.install("install", "--profile", "profiles/jme.conf", src=copy)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("every lesson has a number of its own", done.stderr)
        self.assertIn(needed, done.stderr)
        self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_every_lesson_has_its_files_name_and_a_number_of_its_own_below_the_next_one(self):
        known = hm_jobs.lessons_in(sorted({path.parent for path in FILES}))
        for path in FILES:
            if path.stem == "README":
                continue
            text = path.read_text()
            entries = [line for line in text.splitlines() if line.startswith("- ")]
            numbers = [int(re.match(rf"- \*\*{path.stem}-(\d+) · \S", line)[1]) for line in entries]
            self.assertEqual(len(set(numbers)), len(entries), path)
            self.assertLess(max(numbers), int(re.search(r"^Next number: (\d+)\.$", text, re.M)[1]), path)
            self.assertEqual(numbers, sorted(numbers, reverse=True), path)  # the newest first, as the README says
            for number in numbers:
                self.assertIn(f"{path.stem}-{number}", known)
        self.assertEqual(known["all-1"], "Passing tests are not a look.")
        self.assertEqual(len(known), sum(len(re.findall(r"(?m)^- ", path.read_text())) for path in FILES if path.stem != "README"))

    def test_the_listing_shows_each_number_and_the_one_that_comes_next(self):
        listed = self.box.install("lessons").stdout
        self.assertIn("  all-1 · Passing tests are not a look.", listed)
        self.assertRegex(listed, r"all: \d+ of 30 \(lessons/all\.md\)\n(  all-\d+ · .+\n)+  Next number: \d+\.\n")

    def test_an_entry_without_a_number_a_number_twice_and_one_not_below_the_next_stop_the_install(self):
        for change, needed in (
                (lambda text: text + "- **A new rule.** Why. *Evidence:* a commit.\n", "\"A new rule.\" has no number. Start it with 'all-"),
                (lambda text: text + "- **engineering-9 · A rule of another file.** Why. *Evidence:* a commit.\n", "has no number"),
                (lambda text: text + "- **all-1 · The same number again.** Why. *Evidence:* a commit.\n", "all-1 is there twice"),
                (lambda text: text + "- **all-77 · Ahead of the line.** Why. *Evidence:* a commit.\n", "all-77 is not below 'Next number:"),
                (lambda text: re.sub(r"(?m)^Next number: \d+\.\n", "", text), "has no line 'Next number: <n>.'")):
            copy = self.copy()
            path = copy / "lessons" / "all.md"
            path.write_text(change(path.read_text()))
            self.stopped(copy, needed)

    def test_two_branches_that_each_add_a_lesson_are_told_apart_after_the_merge(self):
        copy = self.copy()
        path = copy / "lessons" / "all.md"
        base = path.read_text()
        new = int(re.search(r"^Next number: (\d+)\.$", base, re.M)[1])

        def adding(*rules: str) -> Path:
            lines = "".join(f"- **all-{new + n} · {rule}** Why. *Evidence:* a commit.\n" for n, rule in reversed(list(enumerate(rules))))
            text = base.replace(f"Next number: {new}.", f"Next number: {new + len(rules)}.")
            side = copy.parent / f"{rules[0][:3]}.md"
            side.write_text(text.replace("- **all-", f"{lines}- **all-", 1))
            return side
        for other, needed in ((("One.",), f"all-{new} is there twice"), (("Two.", "And a third."), f"all-{new} is there twice")):
            mine, theirs, was = adding("Mine."), adding(*other), copy.parent / "was.md"
            was.write_text(base)
            merged = subprocess.run(["git", "merge-file", "-p", "--union", str(mine), str(was), str(theirs)], capture_output=True, text=True).stdout
            self.assertIn("Mine.", merged)
            path.write_text(re.sub(r"(Next number: \d+\.\n)(Next number: \d+\.\n)", r"\1", merged))  # both entries kept, and one of the two lines
            self.stopped(copy, needed)
            free = new + len(other)
            self.stopped(copy, f"Give the later one all-{free}, and the file 'Next number: {free + 1}.'")
            said = re.sub(r"Next number: \d+\.", f"Next number: {free + 1}.", path.read_text())
            path.write_text(said.replace(f"- **all-{new} · Mine.", f"- **all-{free} · Mine."))  # as it says
            self.assertEqual(self.box.install("install", "--profile", "profiles/jme.conf", "--dry-run", src=copy).returncode, 0)

    def test_a_lesson_that_went_leaves_its_number_unused(self):
        copy = self.copy()
        path = copy / "lessons" / "all.md"
        text = path.read_text()
        newest = int(re.search(r"^Next number: (\d+)\.$", text, re.M)[1]) - 1
        path.write_text("\n".join(line for line in text.splitlines() if not line.startswith(f"- **all-{newest} · ")) + "\n")
        self.assertEqual(self.box.install("install", "--profile", "profiles/jme.conf", src=copy).returncode, 0)  # gone, and the line stays
        self.assertIn(f"Next number: {newest + 1}.", self.box.install("lessons", src=copy).stdout)

    def test_the_pages_say_how_a_lesson_is_named_and_counted(self):
        self.installed()
        for page, needed in (("skills/handoff/SKILL.md", ("by its number (`engineering-14`",)),
                             ("lessons/README.md", ("`Next number:`", "never given twice", "better wording keeps the number", "`coordinator lessons`")),
                             ("agent.md", ("`coordinator job lessons J3 --used vehicle-art-7 all-1`", "`coordinator lessons`", "proves nothing")),
                             ("skills/coordinate/SKILL.md", ("coordinator job lessons J3 --used",))):
            for words in needed:
                self.assertIn(words, (SRC / page).read_text(), page)
        self.assertIn("all-1 · Passing tests are not a look.", (self.box.data / "lessons" / "all.md").read_text())


class TallyTest(unittest.TestCase):
    def test_uses_and_wrongs_are_counted_across_projects_and_ordered_for_pruning(self):
        home = Path(tempfile.mkdtemp(prefix="hmtally"))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        notes = {("aaa", "J1"): [{"at": "2026-12-28T10:00:00", "used": ["all-1", "all-2"], "wrong": []}],
                 ("aaa", "J2"): [{"at": "2026-12-30T10:00:00", "used": ["all-2"], "wrong": ["all-3"]}, {"at": "2026-12-31T09:00:00", "used": [], "wrong": ["all-3"]}],
                 ("bbb", "J1"): [{"at": "2026-12-29T10:00:00", "used": ["all-1", "gone-9"], "wrong": []}], ("bbb", "J2"): None}
        for (key, job), said in notes.items():
            folder = home / key / "jobs"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{job}.json").write_text(json.dumps({"id": job, **({"lessons": said} if said else {})}))
        (home / "bbb" / "jobs" / "J3.json").write_text("{half")  # a record that cannot be read counts nothing, and stops nothing
        for n, page in enumerate(("[]", "null", '{"lessons": [7]}', '{"lessons": [{"used": [["all-1"]]}]}', '{"lessons": {"used": 1}}'), 4):
            (home / "bbb" / "jobs" / f"J{n}.json").write_text(page)
        counts = hm_jobs.tally(home)
        self.assertEqual(counts["all-1"], {"used": 2, "wrong": 0, "last": "2026-12-29"})
        self.assertEqual(counts["all-2"], {"used": 2, "wrong": 0, "last": "2026-12-30"})
        self.assertEqual(counts["all-3"], {"used": 0, "wrong": 2, "last": "2026-12-31"})
        known = {f"all-{n}": "A rule." for n in (1, 2, 3, 4, 5)}
        self.assertEqual(hm_jobs.pruning_order(known, counts), ["all-3", "all-4", "all-5", "all-1", "all-2"])  # wrong, never named, longest unused

    def test_a_rule_is_shortened_at_a_word(self):
        self.assertEqual(hm_jobs.short("Passing tests are not a look."), "Passing tests are not a look")
        self.assertEqual(hm_jobs.short("Wait for a process, and stop it, by its own number."), "Wait for a process, and stop")


class RecordTest(CoordinatorCase):
    def opened(self, coordinator: str, project: Path, job: str) -> None:
        folder = self.worktree(project, job.lower())
        done = self.tool(coordinator, "job", "open", job, "--role", "gameplay-engineer", "--name", f"{job.lower()}-lamps", "--worktree", str(folder),
                         "--branch", folder.name, "--base", "1a2b3c4", "--scope", f"{job.lower()}/")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_what_a_handoff_says_of_its_lessons_is_kept_with_the_job_logged_and_counted(self):
        project, root, coordinator = self.coordinated("learn")
        self.opened(coordinator, project, "J3")
        self.opened(coordinator, project, "J4")
        done = self.tool(coordinator, "job", "lessons", "J3", "--used", "all-1", "engineering-1", "all-1")
        self.assertEqual(done.returncode, 0, done.stderr)
        done = self.tool(coordinator, "job", "lessons", "J4", "--used", "all-1", "--wrong", "all-2", "--why", "the scope was\none file")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("reviewed now, like a proposed one", done.stdout)
        rule = hm_jobs.short(hm_jobs.lessons_in([SRC / "lessons"])["engineering-1"])
        self.assertTrue(self.log_of(project).read_text().endswith(
            f'lesson used · all-1 "Passing tests are not a look" · J3\nlesson used · engineering-1 "{rule}" · J3\n'
            'lesson used · all-1 "Passing tests are not a look" · J4\nlesson wrong · all-2 "State scope as paths, not as" · J4: the scope was one file\n'))
        said = json.loads(self.tool(coordinator, "job", "show", "J3").stdout)["lessons"]
        self.assertEqual([(note["used"], note["wrong"]) for note in said], [(["all-1", "engineering-1"], [])])
        listed = self.tool(None, "lessons", "all").stdout.splitlines()  # from any shell, and without hc
        held = sum(1 for line in (SRC / "lessons" / "all.md").read_text().splitlines() if line.startswith("- **"))
        self.assertEqual(listed[0], f"all: {held} lessons, what to look at first when it is full at the top")
        today = said[0]["at"][:10]
        self.assertEqual(listed[1], f"  all-2 · used 0, wrong 1, last {today} · State scope as paths, not as kinds of thing")
        self.assertRegex(listed[2], r"^  all-3 · never named · ")
        self.assertEqual(listed[-1], f"  all-1 · used 2, wrong 0, last {today} · Passing tests are not a look")
        self.assertEqual(self.tool(root, "stats", "today").returncode, 0)  # the readers of the log take the lines as before

    def test_a_number_nobody_has_and_a_wrong_without_a_reason_write_nothing(self):
        project, root, coordinator = self.coordinated("strict")
        self.opened(coordinator, project, "J3")
        before = self.log_of(project).read_text()
        for words, needed in ((("--used", "all-999"), "no lesson has the number all-999"), (("--used", "Passing tests"), "no lesson has the number"),
                              (("--wrong", "all-2"), "needs one line on what happened"), ((), "say which, by their numbers")):
            done = self.tool(coordinator, "job", "lessons", "J3", *words)
            self.assertEqual(done.returncode, 1, words)
            self.assertIn(needed, done.stderr)
        self.assertIn("no J9", self.tool(coordinator, "job", "lessons", "J9", "--used", "all-1").stderr)
        self.assertIn("there is no lessons file nothing", self.tool(coordinator, "lessons", "nothing").stderr)
        self.assertEqual(self.log_of(project).read_text(), before)
        self.assertNotIn("lessons", json.loads(self.tool(coordinator, "job", "show", "J3").stdout))


if __name__ == "__main__":
    unittest.main()
