"""Tests for the coordinator between the root and the workers (the guide, section 7.17). Stdlib only, offline.

They run the installed `bin/coordinator` and `bin/launch` against the real hc, in a private session with a throwaway
home (never the user's core). The agents are stand-ins that report their status the way agent programs do and write
down every message they get, so what these tests show is who hc really tells, and not what a page says about it.
"""
from __future__ import annotations

import argparse
import fcntl
import functools
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import random
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hivemind import OPUS_HIGH, JME, OTHER_USER, ROLES, SRC, STAND_IN, Base, HcCase, ResultsCase, fenced  # noqa: E402

# The same stand-in agent, with a letter box for each terminal: a root and its coordinator work in one folder.
BY_ADDRESS = STAND_IN.replace("os.path.basename(os.getcwd())", 'os.environ["HC_TERMINAL_ID"]')
PNG = b"\x89PNG\r\n\x1a\n"


class InstalledTest(Base):
    def test_the_role_comes_with_its_helper_and_every_path_in_it_is_real(self):
        self.installed()
        data, text = self.box.data, (self.box.templates / "coordinator.md").read_text()
        helper = data / "bin" / "coordinator"
        self.assertEqual(self.box.command("coordinator"), f"{data / 'bin' / 'launch'} {OPUS_HIGH}")
        self.assertTrue(os.access(helper, os.X_OK))
        self.assertEqual(helper.read_bytes(), (SRC / "bin" / "coordinator").read_bytes())
        for place in (helper, data / "agent.md", data / "routing.md", data / "skills" / "coordinate" / "SKILL.md",
                      data / "skills" / "blind-review" / "SKILL.md", self.box.templates / "coordinator.md"):
            self.assertIn(f"`{place}", text)
            self.assertTrue(place.is_file(), place)
        for name in [*ROLES, "coordinator"]:  # no gap left in any role
            self.assertNotRegex((self.box.templates / f"{name}.md").read_text(), r"\{[a-z]+\}")
        kinds = {p.name: p.read_text().strip() for p in (data / "roles").iterdir()}
        self.assertEqual(kinds, {**{role: "worker" for role in ROLES}, "visual-reviewer": "blind", "coordinator": "coordinator"})

    def test_its_rules_say_what_only_the_person_and_the_root_may_do(self):
        self.installed()
        text = (self.box.templates / "coordinator.md").read_text()
        for needed in ("Do what was authorised, and no more", "a finished job is not a go", "a go or an answer only from your root", "is only a claim",
                       "You start every worker yourself", "No manager under you",
                       "Three things go up to the root, and nothing else", "You are not the person", "Never answer a permission question",
                       "Never release a hold while one of its conditions is open", "Never write a `reported`, `read` or `decision` line",
                       "A blind reviewer is told nothing", "It counts when the root has written it in the log", "The log is your memory"):
            self.assertIn(needed, text)
        for role in ROLES:  # and nobody else is told that they could be one
            self.assertNotIn("skills/coordinate/", (self.box.templates / f"{role}.md").read_text(), role)

    def test_a_worker_reports_to_whoever_its_task_names_and_a_blind_reviewer_learns_nothing_of_it(self):
        self.installed()
        for role in ROLES:
            text = (self.box.templates / f"{role}.md").read_text()
            if role == "visual-reviewer":
                self.assertNotIn("coordinator", text.lower())
                continue
            for needed in ("hc send <root>", "which may be the project's coordinator", "to nobody else", "do not force it"):
                self.assertIn(needed, text, role)

    def test_verify_says_so_when_hc_does_not_answer_what_the_launcher_asks(self):
        self.installed()  # the launcher starts nothing without that answer, so it should be found out here and not at the first job
        fake = self.box.root / "old-hc"
        fake.mkdir()
        (fake / "hc").write_text('#!/bin/sh\n[ "$1" = templates ] && echo \'{"templates": []}\' && exit 0\necho "unknown command" >&2\nexit 2\n')
        (fake / "hc").chmod(0o755)
        self.box.env["PATH"] = f"{fake}:{self.box.env['PATH']}"
        done = self.box.install("verify")
        self.assertEqual(done.returncode, 1)
        self.assertIn("FAULT: bin/launch would start nothing: hc did not say which terminals there are", done.stderr)

    def test_a_profile_from_before_the_role_stops_the_install_and_leaves_the_old_one_working(self):
        self.installed()
        before = self.box.files()
        profile = self.box.root / "mine.conf"
        profile.write_text(OTHER_USER.replace("coordinator = mine\n", ""))
        done = self.box.install("install", "--profile", str(profile))
        self.assertEqual(done.returncode, 1)
        self.assertIn("the profile gives no launcher for role 'coordinator'; add it under [roles]", done.stderr)
        self.assertEqual(self.box.files(), before)


class PagesTest(Base):
    """What the root, the coordinator and somebody new to it read. Everything shown can be typed as it stands."""
    pages = ("agent.md", "routing.md", "skills/coordinate/SKILL.md", "examples/coordinator.md")

    def part(self, title: str, page: str = "agent.md") -> str:
        level = "\n#{2,%d} " % title.index(" ")
        return re.split(level, (SRC / page).read_text().split(f"\n{title}")[1])[0]

    def test_every_command_shown_is_one_the_helper_has(self):
        shown = [shlex.split(line)[1:] for page in self.pages for line in fenced("sh", page) if re.match(r"(\S+/)?coordinator ", line)]
        self.assertEqual({words[0] for words in shown}, {"start", "status", "log", "to-root", "discussed", "usage", "job"})
        for words in shown:
            verb = words[:2] if words[0] == "job" else words[:1]  # `job open` has options of its own
            usage = subprocess.run([sys.executable, "-B", str(SRC / "bin" / "coordinator"), *verb, "--help"], capture_output=True, text=True).stdout
            self.assertIn(f"usage: coordinator {' '.join(verb)}", usage)
            for option in [word for word in words if word.startswith("--")]:
                self.assertIn(option, usage, words)

    def test_the_guide_says_who_does_what(self):
        part = self.part("### 7.17 ")
        for needed in ("One coordinator for each project", "starts no worker itself", "What reaches the root", "a decision that only the person can make",
                       "a blocker that needs", "a summary that the root asked for", "`reported`, `read`, `decision` and `decided`", "hc cannot move",
                       "`--take-over`", "`examples/coordinator.md`", "A blind reviewer", "Without a coordinator", "not prevented"):
            self.assertIn(needed, part)
        for reader in ("## 1. ", "## 6. ", "## 7. ", "### 7.1 ", "### 7.5 ", "### 7.6 ", "### 7.12 ", "### 7.13 ", "### 7.16 ", "## 8. ", "## 12. "):
            self.assertIn("7.17", self.part(reader), reader)
        self.assertIn("tests/test_coordinator.py", self.part("## 11. "))

    def test_the_pages_say_which_labels_a_blind_reviewer_gets_and_what_where_may_say(self):
        self.installed()
        for text in (self.part("### 7.17 "), (self.box.templates / "coordinator.md").read_text(), self.part("## Dispatch", "skills/coordinate/SKILL.md")):
            for needed in ("`where`", "names neither the project nor"):
                self.assertIn(needed, text)
        for needed in ("`job` and `launcher`", "its parent's", "`J9 subject · Nettle`", "ends it", "refused"):
            self.assertIn(needed, self.part("### 7.17 "))

    def test_the_root_is_told_from_its_first_message_on(self):
        self.installed()
        helper = f"{self.box.data / 'bin' / 'coordinator'} start"
        self.assertIn(f"`{helper}", self.box.install("snippet").stdout.replace("\n", " "))
        prompt = self.part("## 6. ").split("```text\n")[1].split("```")[0]
        for needed in ("a coordinator does", "bin/coordinator> start", "in my words", "Look in the log yourself"):
            self.assertIn(needed, prompt)

    def test_the_routing_page_says_whose_part_each_section_is(self):
        opening = (SRC / "routing.md").read_text().split("\n## ")[0]
        self.assertIn("With a coordinator", opening)
        self.assertIn("9 with a coordinator", opening)
        part = self.part("## 9. ", "routing.md")
        for message in ("Discussion", "Action", "Status", "Read", "Review", "An answer"):
            self.assertRegex(part, rf"\n\| \*\*{message}\*\* \|")

    def test_every_page_says_how_little_reaches_the_root(self):
        self.installed()
        role = (self.box.templates / "coordinator.md").read_text()
        skill, example = ((SRC / page).read_text() for page in ("skills/coordinate/SKILL.md", "examples/coordinator.md"))
        guide, routing = self.part("### 7.17 "), self.part("## 9. ", "routing.md")
        for page, text in (("guide", guide), ("routing", routing), ("role", role), ("skill", skill), ("example", example)):
            for rule, needed in (("a summary", "two lines at most"), ("a new root", "never to the new root"), ("the tree", "Herdr"), ("a quick root", "at once")):
                self.assertIn(needed, text, f"{page}: {rule}")
        for page, text in (("guide", guide), ("skill", skill), ("example", example)):
            self.assertIn("Summary · ", text, page)
        self.assertRegex(routing, r"\n\| \*\*Status\*\* \|.*at once.*\|.*in the log.*two lines at most")
        self.assertIn("Answer me at once", self.part("## 6. "))
        self.assertIn("herdr-app do terminal.keep --terminal t2", guide)
        for page in self.pages:  # Herdr finds a worker by who started it: no label for it, and least of all on a blind reviewer
            self.assertEqual([line for line in fenced("sh", page) if "hc run " in line and "herdr." in line], [], page)

    def test_a_guided_review_is_the_roots_and_its_answers_reach_the_work(self):
        self.installed()
        for title, page, needed in (("### 7.8 ", "agent.md", ("`guided-review`", "D7 deferred · ", "P4 tried · ", "D6 decided · ")),
                                    ("### 7.17 ", "agent.md", ("`guided-review`", "`decided`", "`tried`", "`skipped`", "`deferred`", "`reopened`", "`D5 open · ")),
                                    ("## 9. ", "routing.md", ("guided-review", "put off")),
                                    ("## 11. ", "agent.md", ("`files: check.py`", "tests/test_guided_review.py")),
                                    ("## 12. ", "agent.md", ("the skills with the files their headers name",)),
                                    ("## When you start", "skills/coordinate/SKILL.md", ("../guided-review/outstanding.py", "put off")),
                                    ("## When the root writes", "skills/coordinate/SKILL.md", ("put off", "`D5 open · ")),
                                    ("## Tests", "README.md", ("tests/test_guided_review.py",))):
            for words in needed:
                self.assertIn(words, self.part(title, page), f"{page}, {title}")
        rules = (self.box.templates / "coordinator.md").read_text()
        for word in ("decided", "tried", "skipped", "put off"):
            self.assertIn(word, rules.split("**You are not the person.**")[1].split("\n")[0])
        self.assertTrue((self.box.data / "skills" / "coordinate" / ".." / "guided-review" / "outstanding.py").is_file())

    def test_the_guide_and_the_skill_say_when_the_root_closes_what_was_discussed(self):
        rule, cards, table = self.part("#### Results: what the person is told"), self.part("#### Cards: what the person sees"), self.part("### 7.17 ")
        for needed in ("coordinator discussed J3 r2 ", "--replaced J3 r1", "at once", "never says that they read", "When in doubt it stays", "a change of subject", "Only you"):
            self.assertIn(needed, rule)
        self.assertNotIn("until the person says it is read", (SRC / "agent.md").read_text())
        self.assertIn("talked it through", cards.split("leaves the list")[1])
        self.assertIn("`coordinator discussed`", table.split("| The log (7.9) |")[1].split("\n")[0])
        self.assertIn("coordinator discussed", (SRC / "skills" / "guided-review" / "SKILL.md").read_text())
        self.assertRegex(self.part("## 9. ", "routing.md"), r"\n\| \*\*Discussed\*\* \| [^|]*`coordinator discussed` \(7\.9\) \| Nothing \|")
        self.assertIn("coordinator discussed J8 r1 ", (SRC / "examples" / "what-finished.md").read_text())
        self.installed()
        rules = (self.box.templates / "coordinator.md").read_text()
        self.assertIn("discussed", rules.split("**You are not the person.**")[1].split("\n")[0])

    def test_a_small_lesson_waits_for_nobody_and_a_push_always_does(self):
        self.installed()
        rule = self.part("## 10. ")
        for needed in ("**A small one needs no go:**", "a new entry in a lessons file, or better wording of one", "on this computer", "as one job",
                       "**Anything else needs the person's go:** a rule, a role, a protocol, a skill's steps, a launcher or code", "**So does every push**"):
            self.assertIn(needed, rule)
        step = next(line for line in self.part("## A handoff", "skills/coordinate/SKILL.md").splitlines() if "**Lessons,**" in line)
        for needed in ("needs no go", "in one job", "deferred: needs a go", "push"):
            self.assertIn(needed, step)
        self.assertIn("A small shared lesson needs no go", (self.box.templates / "coordinator.md").read_text())
        self.assertIn("needs no go on this computer. A push always does", (SRC / "lessons" / "README.md").read_text())
        for page in (*self.pages, "lessons/README.md", "protocol/coordinator.md", "README.md"):  # and no page says the opposite
            self.assertNotRegex((SRC / page).read_text(), r"needs their say first|leave it for the root|deferred: for the root", page)

    def test_the_pages_hold_new_jobs_at_the_figure_the_helper_has_and_say_when_they_go_on(self):
        self.installed()
        figure = re.search(r"^WEEK = (\d+) ", (SRC / "bin" / "coordinator").read_text(), re.M)[1]
        rule = self.part("### 7.5 ")
        for needed in ("before each new job", f"**At {figure}% or more", "let the running ones finish", "Once the time in that line has passed, or on the person's word",
                       "does not end a hold", "`Usage decided · ", "once in the log", "no fixed number of workers", "`[usage:<wrapper>]`", "Another account"):
            self.assertIn(needed, rule)
        self.assertIn("a `command` that prints it", self.part("## 4. "))
        first = self.part("## Dispatch", "skills/coordinate/SKILL.md").strip().splitlines()[0]
        for page, text in (("skill", first), ("role", (self.box.templates / "coordinator.md").read_text()), ("routing", self.part("## 5. ", "routing.md"))):
            self.assertIn(f"{figure}%", text, page)
        self.assertIn("`coordinator usage`", first)
        self.assertIn(f"{self.box.data / 'bin' / 'coordinator'} usage", (self.box.templates / "coordinator.md").read_text())
        self.assertIn("`Usage held`", self.part("### 7.17 ").split("**What reaches the root**")[1].split("a summary that the root asked for")[0])
        for page in self.pages:  # what a plugin is called, and where it is, is the profile's to say
            self.assertNotRegex((SRC / page).read_text(), r"usage-guard|plugins/cache", page)

    def test_the_skill_says_what_is_done_at_four_hours(self):
        part = self.part("## Between messages", "skills/coordinate/SKILL.md")
        shown = [shlex.split(code)[1:] for code in re.findall(r"`(coordinator [^`]+)`", part)]
        self.assertEqual({words[0] for words in shown}, {"wait", "look", "status"})
        for words in shown:
            usage = subprocess.run([sys.executable, "-B", str(SRC / "bin" / "coordinator"), words[0], "--help"], capture_output=True, text=True).stdout
            self.assertIn(f"usage: coordinator {words[0]}", usage)
        for needed in ("four hours", "after each look", "`split`", "`lighter`", "goes on", "hc wait --children any --timeout 590",
                       "Every 20 minutes at the latest", "blocked, in error or quiet for too long"):
            self.assertIn(needed, part)
        for needed in ("never go more than **20 minutes** without looking", "four hours"):
            self.assertIn(needed, self.part("### 7.11 "))

    def test_somebody_with_an_older_install_finds_the_steps(self):
        part = self.part("## 12. ")
        for needed in ("without the coordinator", "`coordinator = <launcher>`", "`snippet`", "To go back"):
            self.assertIn(needed, part)
        self.assertIn("One coordinator", (SRC / "README.md").read_text())


class LogWordsTest(ResultsCase):
    plain = ["J3 dispatched · j3-lamps (t4) · vehicle-artist", "J3 subject · Nettle", "J3 handoff · commit 9f8e7d6",
             "J3 r1 result · stage: branch · what: the lamps match · see: docs/a.png · needs you: P1 · next: join it · subject: Nettle · tell: decide",
             "J3 r1 reported · 29 Dec 18:00", "J4 dispatched · j4-times (t5) · simulation-engineer", "J4 handoff · commit 1a2b3c4", "J4 closed · t5 removed"]
    extra = ['J3 authorised · "fix the lamps" (the person, 29 Dec 17:00) · scope: art/nettle/', "J3 blocked · asks to delete a folder · needs: yes or no",
             "J3 sent to root · t1 · 29 Dec 17:20", "J3 resumed · the person said no", "D5 asked · Nettle · how wide? · from: J3", "D5 sent to root · t1 · 29 Dec 17:31",
             "J4 waits for J3 · decision: D5, how wide (the person) · source: art/ · needs: J3 built it · released by: root · now: before · held: after",
             "J3 released v1 · art/nettle/ at 9f8e7d6 · told J4", "J3 r1 sent to root · t1 · 29 Dec 17:50",
             'lesson shared · vehicle-art "Match the lens" · J3 · deferred: for the root',
             "J3 four hours · goes on: the last pictures are running, done within the hour",
             "Summary · how far are the lamps? · J3 has handed in, and J4 waits for D5", "Summary · how far are the lamps? · next: the blind review",
             "Usage held · 86% of the week used · until Fri 1 Jan 10:00, or the person's word · held: J7, J8", "Usage sent to root · t1 · 29 Dec 17:55",
             'Usage decided · "start J7 anyway" (the person, 31 Dec 09:10)', "Usage goes on · the week has turned over", "Usage unknown · the reading is old"]
    review = ['D5 deferred · "after the weekend" (the person, 29 Dec 10:20) · back: 2027-01-04', 'P1 skipped · "not now" (the person, 29 Dec 10:21)',
              "D5 open · J4 has handed off", 'D5 decided · "12" (the person, 29 Dec 10:22) · covers: the band · not: the release',
              'D5 reopened · "go back to D5" (the person, 29 Dec 10:23)', "D5 also · from: J4", "D9 same as D5", "P1 waits · J4", 'P1 tried · "it is fine" (the person, 29 Dec 10:24)',
              "Not asked · it is in 0.13 · from: J4 handoff 2", "Guided review · stopped 29 Dec 10:40 · decided D5 · skipped P1 · next: P1"]

    def test_the_coordinators_own_lines_change_nothing_for_whoever_reads_the_log(self):
        mod = SRC / "integrations" / "herdr-catchup" / "mods" / "hm-catchup"
        (self.project / "cards.json").write_text(json.dumps({"project": str(self.project), "controller": "t1", "places": {}, "jobs": {}}))

        def seen() -> list:
            tools = [["catchup.py", "list", "--project", str(self.project)],
                     *[["subjects.py", verb, "--file", str(self.project / "cards.json"), "--project", str(self.project)] for verb in ("show", "words")]]
            said = [subprocess.run([sys.executable, "-I", "-X", "utf8", str(mod / tool), *args], capture_output=True, text=True, timeout=60) for tool, *args in tools]
            self.assertEqual([done.returncode for done in said], [0, 0, 0], [done.stderr for done in said])
            return [self.missing(), *(re.sub(r'"at": \d+', "", done.stdout) for done in said)]  # which line of the file it is
        self.log("2026-12-29", *self.plain)
        before = seen()
        self.assertEqual(self.keys(), ["NO RESULT J4", "UNREAD J3 r1"])
        (self.runs / "worker-log-2026-12-29.md").unlink()
        for line in self.plain:  # all of them, at every place
            self.log("2026-12-29", line, *self.extra, *self.review)
        self.assertEqual(seen(), before)  # a result is answered by its own decision line: a question put off is still on its card

    def test_a_guided_review_finds_in_them_what_is_really_asked_and_nothing_else(self):
        def asked(*extra: str) -> list[str]:
            """What it lists when these lines stand after every line of the log."""
            (self.runs / "worker-log-2026-12-29.md").unlink(missing_ok=True)
            for line in self.plain:
                self.log("2026-12-29", line, *extra)
            done = subprocess.run([sys.executable, "-I", "-B", str(SRC / "skills" / "guided-review" / "outstanding.py"), "--logs", str(self.runs)],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            return sorted(re.match(r"[A-Z ]+ [A-Z]\d+( r\d+)?", line)[0] for line in done.stdout.split("\n\n")[0].splitlines())
        before = asked()
        self.assertEqual(before, ["CHECK J4", "NOT LISTED P1"])
        for line in self.extra:
            if not re.match(r"D5 |J3 blocked|J4 waits", line):  # these are about a question
                self.assertEqual(asked(line), before, line)
        self.assertEqual(asked(*self.extra), [*before, "OPEN D5"])


class SameListTest(ResultsCase):
    """The guide's command, outstanding.py (which `coordinator discussed` goes by) and the panel list the same results for the same log."""
    WORDS = '"{w}" (the person, 28 Dec 18:20)'
    OLD = ["{k} result · stage: branch · what: {w}", "{k} result · stage: branch · what: {w} · needs you: nothing · next: join it", "{k} reported · 28 Dec 09:10",
           "{k} reported · retrospective", "{k} read · " + WORDS, "{k} read · the person has seen it", '{k} read · "yes" (the root, 28 Dec)',
           "{j} decision · " + WORDS, "{k} decision · " + WORDS, "{j} handoff · commit 1a2b3c4", "{j} closed · t4d removed", "{j} no result · a review"]
    NEW = ["{k} result · what: {w} · subject: Nettle · tell: history", "{k} result · what: {w} · subject: Nettle · tell: ready", "{k} result · what: {w} · tell: history · a review",
           "{k} result · what: {w} · needs you: D1 · tell: decide", "{k} tell · history", "{k} tell · history · superseded by J8 r1", "{k} tell · issue · fog",
           "{k} tell · decide · P2 is still open", "{j} subject · Nettle", "D1 asked · Nettle · which? · from: {k}", "D1 decided · " + WORDS]
    DISCUSSED = ["{k} tell · history · discussed · " + WORDS]

    @staticmethod
    def load(path: str):
        spec = importlib.util.spec_from_file_location(Path(path).stem, SRC / path)
        module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, sys, "dont_write_bytecode", sys.dont_write_bytecode)
        sys.dont_write_bytecode = True
        self.outstanding = self.load("skills/guided-review/outstanding.py")
        self.catchup = self.load("integrations/herdr-catchup/mods/hm-catchup/catchup.py")

    def lists(self) -> tuple[list[str], list[str], list[str]]:
        """What each of the three calls pending or unread."""
        guide = sorted(key for key in self.keys() if not key.startswith("NO RESULT"))
        records = self.outstanding.Records(date.today())
        for path in sorted(self.runs.iterdir()):
            records.log(path, path.read_text())
        review = sorted(f"{'UNREAD' if result.posted else 'PENDING'} {key}" for key, result in records.results.items() if result.listed())
        said = self.catchup.listing(self.project)
        panel = sorted(f"{name.upper()} {item['job']} {item['rev']}" for name in ("unread", "pending") for item in said[name])
        return guide, review, panel

    def test_they_agree_after_every_kind_of_line_in_any_order(self):
        dice, seen = random.Random(141), set()
        for kinds in (self.OLD, self.OLD + self.NEW, self.OLD[:5] + self.NEW + self.DISCUSSED * 4):
            for turn in range(150):
                for path in self.runs.iterdir():
                    path.unlink()
                for day in ("2026-12-27", "2026-12-28"):
                    self.log(day, *(dice.choice(kinds).format(j=(job := f"J{dice.randint(1, 2)}"), k=f"{job} r{dice.randint(1, 2)}", w="fine as it is")
                                    for _ in range(dice.randint(1, 12))))
                guide, review, panel = self.lists()
                self.assertEqual((review, panel), (guide, guide), "\n".join(path.read_text() for path in sorted(self.runs.iterdir())))
                seen.update(key.split()[0] for key in guide)
        self.assertEqual(seen, {"PENDING", "UNREAD"})

    def test_a_discussed_result_is_off_every_list_until_there_is_news_about_it(self):
        self.log("2026-12-28", "J3 r1 result · stage: branch · what: lamps · needs you: nothing", "J3 r1 reported · 28 Dec 09:10", "J3 r2 result · stage: built · what: both")
        self.assertEqual(self.lists(), (["PENDING J3 r2", "UNREAD J3 r1"],) * 3)
        self.log("2026-12-28", 'J3 r1 tell · history · discussed · "fine, leave them" (the person, 28 Dec 18:20)')
        self.assertEqual(self.lists(), (["PENDING J3 r2"],) * 3)
        self.assertNotIn("J3 r1", self.catchup.listing(self.project)["read"])  # nobody said that it was read
        self.log("2026-12-29", "J3 r1 tell · issue · the lamps vanish in fog")
        self.assertEqual(self.lists(), (["PENDING J3 r2", "UNREAD J3 r1"],) * 3)


@unittest.skipUnless(shutil.which("hc") and shutil.which("zsh") and shutil.which("git"), "hc, zsh and git are needed")
class CoordinatorCase(HcCase):
    """A root, its project and stand-in agents. `hc keys` here is the person's hand at the keyboard."""
    zshrc = "codexjj() { claudejj }\nclaudejj() { %s \"$HOME/stand-in.py\" }\n" % shlex.quote(sys.executable)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.box.home / "stand-in.py").write_text(BY_ADDRESS)
        cls.script = str(cls.box.data / "bin" / "coordinator")

    # --- the people and places of a test

    def project(self, name: str) -> Path:
        """A repository with one commit and today's run log."""
        folder = self.box.work / name
        (folder / "docs" / "runs").mkdir(parents=True)
        self.git(folder, "init", "-q", "-b", "main")
        self.git(folder, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "base")
        self.log_of(folder).write_text("the run starts\n")
        return folder

    def git(self, folder: Path, *args: str) -> None:
        done = subprocess.run(["git", "-C", str(folder), *args], env=self.box.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)

    def worktree(self, project: Path, name: str) -> Path:
        folder = self.box.work / f"{project.name}-{name}"
        self.git(project, "worktree", "add", "-q", "-b", name, str(folder))
        return folder

    @staticmethod
    def log_of(project: Path) -> Path:
        return project / "docs" / "runs" / f"worker-log-{date.today()}.md"

    def root(self, project: Path, name: str) -> str:
        address = self.started("--name", name, "--cwd", str(project), sys.executable, str(self.box.home / "stand-in.py"))["address"]
        self.addCleanup(self.hc, "kill", address)
        self.until(lambda: self.status(address) == "idle", f"{name} is ready")
        return address

    def coordinated(self, name: str) -> tuple[Path, str, str]:
        """A project, its root and its coordinator."""
        project = self.project(name)
        root = self.root(project, f"{name}-root")
        done = self.tool(root, "start", "Authorised: the lamps.", cwd=project)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        coordinator = self.coordinators(project)[0]
        self.addCleanup(self.close_all, project)
        self.until(lambda: self.inbox(coordinator), "the coordinator's first message")
        return project, root, coordinator

    # --- acting as one of them

    def by(self, terminal: str, *args: str) -> subprocess.CompletedProcess:
        """An hc command typed in that terminal: hc takes the caller from this variable."""
        return subprocess.run(["hc", *args], env=dict(self.box.env, HC_TERMINAL_ID=terminal), capture_output=True, text=True,
                              timeout=120, stdin=subprocess.DEVNULL)

    def tool(self, terminal: str | None, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        env = dict(self.box.env, HC_TERMINAL_ID=terminal) if terminal else self.box.env
        return subprocess.run([self.script, *args], env=env, cwd=cwd or self.box.work, capture_output=True, text=True,
                              timeout=120, stdin=subprocess.DEVNULL)

    def dispatch(self, by: str, name: str, role: str, folder: Path, *options: str, job: str | None = "J3",
                 task: str = "J3. Goal: the lamps.") -> dict:
        """The guide's command, from the terminal `by`. What came of it is what hc says once the launcher has had its say."""
        label = ["--label", f"job={job}"] if job else []
        done = self.by(by, "run", "--bg", "--outlive-parent", *options, "--name", name, *label, "--cwd", str(folder), role, task)
        self.assertEqual(done.returncode, 0, done.stderr)
        address = json.loads(done.stdout)["address"]
        self.addCleanup(self.hc, "kill", address)
        self.until(lambda: self.got(address)["state"] == "finished" or self.status(address), f"{name} started or was refused")
        return self.got(address)

    def refused(self, facts: dict, *needed: str) -> None:
        said = re.sub(r"\s+", " ", self.hc("read", facts["address"]).stdout)
        self.assertEqual((facts["state"], facts["exit_code"]), ("finished", 78), said)
        for words in ("hivemind launch:", "Nothing was started", *needed):
            self.assertIn(words, said)

    # --- looking

    def coordinators(self, project: Path) -> list[str]:
        live = json.loads(self.hc("ls", "--json").stdout)["terminals"]
        return [t["address"] for t in live if t.get("template") == "coordinator" and t["cwd"] == str(project)]

    def close_all(self, project: Path) -> None:
        for terminal in json.loads(self.hc("ls", "--json").stdout)["terminals"]:
            if terminal["cwd"].startswith(str(project)):
                self.hc("kill", terminal["address"])

    def inbox(self, address: str) -> list[str]:
        path = self.box.home / f"got-{address}.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def status(self, terminal: str) -> str:
        return (self.got(terminal).get("status") or {}).get("state", "")

    def until(self, check, what: str) -> None:
        for _ in range(100):
            if check():
                return
            time.sleep(0.1)
        self.fail(f"never happened: {what}")

    def never(self, check, what: str) -> None:
        """Long enough for hc to have typed it: a note or a message reaches a stand-in within a second."""
        time.sleep(2.5)
        self.assertFalse(check(), what)


class VerifyTest(CoordinatorCase):
    def test_verify_asks_the_real_hc_what_the_launcher_asks(self):
        done = self.box.install("verify")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("ok: hc answers bin/launch", done.stdout)
        self.assertIn("ok: hc lists coordinator", done.stdout)


class OneCoordinatorTest(CoordinatorCase):
    """One for each project, started by its root, and no manager under a manager."""

    def test_the_root_starts_one_and_repeating_it_starts_nothing(self):
        project, root, coordinator = self.coordinated("lone")
        facts = self.got(coordinator)
        self.assertEqual((facts["template"], facts["parent"], facts["labels"]["root"], facts["die_with_parent"]),
                         ("coordinator", root, root, False))
        first = self.inbox(coordinator)[0]
        for needed in ("Authorised: the lamps.", f"Project: {project}", f"The root is {root}", self.script):
            self.assertIn(needed, first)
        again = self.tool(root, "start", "Authorised: the lamps.", cwd=self.worktree(project, "elsewhere"))  # a worktree is the same project
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn(f"already live: {coordinator}", again.stdout)
        self.assertIn("was not sent", again.stdout)  # or a job repeated after a restart would be done twice
        self.assertEqual(self.coordinators(project), [coordinator])
        self.never(lambda: len(self.inbox(coordinator)) > 1, "a second first message")

    def test_two_starts_at_the_same_moment_give_one(self):
        project = self.project("twice")
        root = self.root(project, "twice-root")
        self.addCleanup(self.close_all, project)
        done = []
        threads = [threading.Thread(target=lambda: done.append(self.tool(root, "start", "Go.", cwd=project))) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([d.returncode for d in done], [0, 0, 0], [d.stderr for d in done])
        self.assertEqual(len(self.coordinators(project)), 1)
        self.assertEqual(sum("already live" in d.stdout for d in done), 2)

    def test_two_projects_have_one_each_and_the_name_says_nothing_about_either(self):
        one, _root, first = self.coordinated("gorse-rally")
        two, _root, second = self.coordinated("kestrel-site")
        names = [self.got(first)["name"], self.got(second)["name"]]
        self.assertNotEqual(*names)
        for name in names:  # a blind reviewer is told the name of whoever starts it
            self.assertRegex(name, r"^coord-[0-9a-f]{6}$")
        self.assertEqual((self.coordinators(one), self.coordinators(two)), ([first], [second]))

    def test_no_manager_under_a_manager(self):
        project, root, coordinator = self.coordinated("deep")
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        for who in (coordinator, worker):
            done = self.tool(who, "start", "Go.", cwd=project)
            self.assertEqual(done.returncode, 1)
            self.assertIn("only a root starts a coordinator", done.stderr)
            self.refused(self.dispatch(who, f"sub-{who}", "coordinator", self.project(f"deep-{who}")), "only a root starts a coordinator")
        self.refused(self.dispatch(worker, "j4-helper", "gameplay-engineer", self.worktree(project, "j4"), job="J4"), "workers do not start workers")
        elsewhere = self.project("deep-other")  # not even in another project
        self.refused(self.dispatch(worker, "j5-helper", "gameplay-engineer", elsewhere, job="J5"), "workers do not start workers")
        self.assertEqual(self.coordinators(project), [coordinator])
        self.assertEqual([m for m in self.inbox(root) if "exited" in m], [])

    def test_a_coordinator_started_by_hand_has_to_be_the_projects_one(self):
        project = self.project("byhand")
        root = self.root(project, "byhand-root")
        self.refused(self.dispatch(root, "my-manager", "coordinator", project), f"{self.script} start")
        orphan = self.started("--name", "nobodys", "--cwd", str(project), "coordinator", "Go.")["address"]
        self.until(lambda: self.got(orphan)["state"] == "finished", "refused")
        self.refused(self.got(orphan), "needs a live root")


def helper_module():
    """The helper as a module, to ask its rules one by one."""
    loader = importlib.machinery.SourceFileLoader("hm_coordinator", str(SRC / "bin" / "coordinator"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    written, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = written
    return module


WRITER = """
import importlib.machinery, importlib.util, sys, datetime, time
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("helper", sys.argv[1])
helper = importlib.util.module_from_spec(importlib.util.spec_from_loader("helper", loader)); loader.exec_module(helper)
class Day(datetime.date):
    @classmethod
    def today(cls): return cls.fromisoformat(sys.argv[3])
helper.date = Day
print("ready", flush=True); sys.stdin.readline()
for turn in range(int(sys.argv[5])):
    _, lines = helper.write(helper.Path(sys.argv[2]), [f"{sys.argv[6]}? asked · {sys.argv[4]} · question {turn}"])
    print(lines[0], flush=True)
"""


class NumbersTest(unittest.TestCase):
    """The log hands out the next free number itself, in the step that writes the line."""

    def setUp(self):
        self.box = Path(tempfile.mkdtemp(prefix="gdn"))
        self.addCleanup(shutil.rmtree, self.box, ignore_errors=True)
        self.runs = self.box / "runs"
        self.runs.mkdir()
        patched = mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(self.box / "state"), "HC_TERMINAL_ID": ""})
        patched.start()
        self.addCleanup(patched.stop)
        self.helper = helper_module()

    def old(self, day: str, *lines: str) -> Path:
        path = self.runs / f"worker-log-{day}.md"
        path.write_text("".join(line + "\n" for line in lines))
        return path

    def write(self, *lines: str) -> list[str]:
        path, written = self.helper.write(self.runs, list(lines))
        self.assertTrue(path.read_text().endswith("".join(line + "\n" for line in written)))
        return written

    def refused(self, needed: str, *lines: str) -> None:
        before = {path.name: path.read_bytes() for path in self.runs.iterdir()}
        with self.assertRaises(self.helper.Refused) as why:
            self.helper.write(self.runs, list(lines))
        self.assertIn(needed, str(why.exception))
        self.assertIn("Nothing was written", str(why.exception))
        self.assertEqual({path.name: path.read_bytes() for path in self.runs.iterdir()}, before)

    def test_the_first_is_one_and_an_older_log_counts(self):
        self.assertEqual(self.write("D? asked · Nettle · how wide"), ["D1 asked · Nettle · how wide"])
        self.old("2026-11-03", "D41 asked · Nettle · how long", 'D41 decided · "long" (the person, 3 Nov 10:00)', "P7 asked · Nettle · drive it")
        self.assertEqual(self.write("D? asked · Nettle · how high", "P? asked · Nettle · try it", "D? asked · Nettle · how low"),
                         ["D42 asked · Nettle · how high", "P8 asked · Nettle · try it", "D43 asked · Nettle · how low"])
        self.assertEqual(self.write('D? decided · "yes" (the person, 4 Nov 10:00)'), ['D44 decided · "yes" (the person, 4 Nov 10:00)'])

    def test_a_number_that_is_only_named_is_taken_too(self):
        self.old("2026-11-03", "J9 planned · Nettle · the lamps · scope a/ · needs D12, P3", "J3 r1 result · what: lamps · needs you: D9 · tell: decide", "a D3D14 driver, and 3D77")
        self.assertEqual(self.write("D? asked · Nettle · how wide", "P? asked · Nettle · try it"), ["D13 asked · Nettle · how wide", "P4 asked · Nettle · try it"])

    def test_a_line_about_an_existing_number_takes_no_new_one(self):
        self.old("2026-11-03", "D41 asked · Nettle · how long")
        lines = ['D41 decided · "long" (the person, 3 Nov 10:00)', "D41 open · J8 has handed off", "D40 same as D41", "D41 also · from: J4", "J3 subject · Nettle", "why D? and not P?"]
        self.assertEqual(self.write(*lines), lines)
        self.assertEqual(self.write("D50 asked · Nettle · said aloud before"), ["D50 asked · Nettle · said aloud before"])  # a free one may be named

    def test_a_number_that_another_question_has_is_refused_and_says_the_way_out(self):
        self.old("2026-11-03", "D41 asked · Nettle · how long")
        self.refused("D? asked · …", "D41 asked · Gorse · how loud")
        self.refused("D42", "D42 asked · Gorse · how loud", "D42 asked · Nettle · how wide")  # in one command too
        self.assertEqual(self.write("D41 asked · nettle · how long is the tail"), ["D41 asked · nettle · how long is the tail"])  # the same question in other words

    def test_a_job_number_is_not_handed_out_here(self):
        self.refused("J numbers are the coordinator's", "J? authorised · the lamps")

    def test_a_log_that_cannot_be_read_gives_no_number(self):
        old = self.old("2026-11-03", "D41 asked · Nettle · how long")
        old.chmod(0)
        self.addCleanup(old.chmod, 0o600)
        with self.assertRaises(self.helper.Refused) as why:
            self.helper.write(self.runs, ["D? asked · Nettle · how wide"])
        self.assertIn("cannot be counted", str(why.exception))
        self.assertEqual(self.write("J3 resumed · said yes"), ["J3 resumed · said yes"])  # a line without a new number goes on

    def test_the_lock_is_not_the_folder_that_the_clock_holds(self):
        held = os.open(self.runs, os.O_RDONLY)
        self.addCleanup(os.close, held)
        fcntl.flock(held, fcntl.LOCK_EX)  # a project that keeps its logs at its top: the clock has that folder for as long as it runs
        began = time.monotonic()
        self.assertEqual(self.write("D? asked · Nettle · how wide"), ["D1 asked · Nettle · how wide"])
        self.assertLess(time.monotonic() - began, 2)

    def test_writers_at_the_same_moment_never_get_the_same_number_also_over_midnight(self):
        self.old("2026-11-03", "D41 asked · Nettle · how long")
        writers = [subprocess.Popen([sys.executable, "-c", WRITER, str(SRC / "bin" / "coordinator"), str(self.runs), day, f"writer {number}", "50", "D"],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                   for number, day in enumerate(["2026-12-31", "2027-01-01"] * 4)]  # half of them write in the log of the next day
        for writer in writers:
            self.assertEqual(writer.stdout.readline(), "ready\n")
        for writer in writers:
            writer.stdin.write("go\n")
            writer.stdin.flush()
        told = [line for writer in writers for line in writer.communicate(timeout=60)[0].splitlines()]
        self.assertEqual(len(told), 400)
        self.assertEqual(sorted(int(line.split()[0][1:]) for line in told), list(range(42, 442)))  # each its own, and no gap
        kept = [line for day in ("2026-12-31", "2027-01-01") for line in (self.runs / f"worker-log-{day}.md").read_text().splitlines()]
        self.assertEqual(sorted(kept), sorted(told))  # and each was told the number that its own line has


class NumberedLogTest(CoordinatorCase):
    def test_the_root_and_the_coordinator_ask_at_once_and_each_is_told_its_own(self):
        project, root, coordinator = self.coordinated("numbers")
        (project / "docs" / "runs" / "worker-log-2026-11-03.md").write_text("D358 asked · Nettle · how long\n")
        told = []
        for turn in range(12):
            said = [None, None]

            def ask(place: int, who: str) -> None:
                said[place] = self.tool(who, "log", f"D? asked · Card {place} · question {turn}", cwd=project)
            threads = [threading.Thread(target=ask, args=(place, who)) for place, who in enumerate((root, coordinator))]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            for place, done in enumerate(said):
                self.assertEqual(done.returncode, 0, done.stderr)
                number = re.search(r"^(D\d+) is the number of: asked · Card (\d) · question (\d+)$", done.stdout, re.M)
                self.assertEqual((int(number[2]), int(number[3])), (place, turn))
                self.assertIn(f"{number[1]} asked · Card {place} · question {turn}\n", self.log_of(project).read_text())
                told.append(int(number[1][1:]))
        self.assertEqual(sorted(told), list(range(359, 383)))

    def test_the_coordinator_still_writes_no_answer(self):
        project, root, coordinator = self.coordinated("noanswer")
        before = self.log_of(project).read_text()
        done = self.tool(coordinator, "log", 'D? decided · "yes" (the person, 29 Dec 10:00)')
        self.assertEqual(done.returncode, 1)
        self.assertIn("only the root writes", done.stderr)
        self.assertEqual(self.log_of(project).read_text(), before)
        self.assertIn("D1 is the number of: decided", self.tool(root, "log", 'D? decided · "yes" (the person, 29 Dec 10:00)', cwd=project).stdout)


class BareShellRuleTest(unittest.TestCase):
    """What counts as a shell with nothing in it. Every doubt has to say so, because what is taken for bare is ended."""

    def setUp(self):
        self.helper = helper_module()
        self.shell = {"address": "t2", "name": "coord-1a2b3c", "state": "live", "template": None, "argv": ["/bin/zsh", "-l"], "pid": 500, "status": None,
                      "reported": False, "labels": {"root": "t1"}, "foreground": {"pid": 500, "name": "zsh", "argv": ["/bin/zsh", "-l"], "cwd": "/w"}}
        self.processes = {500: (1, "zsh")}

    def doubt(self, processes: dict | None = None, **changed) -> str | None:
        with mock.patch.object(self.helper, "processes", lambda: self.processes if processes is None else processes):
            return self.helper.not_bare({**self.shell, **changed})

    def test_a_shell_that_waits_for_its_first_command_is_bare(self):
        self.assertIsNone(self.doubt())
        for argv in (["-zsh"], ["/bin/sh", "-l"], ["bash"], ["/opt/homebrew/bin/fish", "--login"], ["zsh", "-il"]):
            self.assertIsNone(self.doubt(argv=argv, foreground={**self.shell["foreground"], "argv": argv}), argv)
        self.assertIsNone(self.doubt(template="coordinator"))  # whatever hc still calls it, the shell is all that was started in it

    def test_every_doubt_is_said(self):
        agent = {"pid": 501, "name": "claude", "argv": ["claude"], "cwd": "/w"}
        launch = ["sh", "-c", "/x/bin/launch claudejj --model opus"]
        for needed, changed in {
            "claude runs in it": {"foreground": agent},
            "it reported": {"reported": True},
            "blocked": {"status": {"state": "blocked", "kind": "permission"}},
            "was started as": {"argv": launch},
            "sh runs in it": {"foreground": {"pid": 500, "name": "sh", "argv": launch, "cwd": "/w"}},
            "was started as node": {"argv": ["node", "agent.js"]},
            "was started as zsh": {"argv": ["zsh", "start-agent.sh"]},
            "hc does not say what runs": {"foreground": None},
            "hc does not say": {"pid": None},
            "another process": {"foreground": {**self.shell["foreground"], "pid": 777}},
        }.items():
            self.assertIn(needed, self.doubt(**changed) or "taken for bare", changed)
        self.assertIn("claude (501)", self.doubt({500: (1, "zsh"), 501: (500, "claude")}))  # put to sleep, or in the background
        self.assertIn("node (502)", self.doubt({500: (1, "zsh"), 501: (500, "sh"), 502: (501, "node")}))
        self.assertIn("no such process", self.doubt({1: (0, "launchd")}))
        with mock.patch.object(self.helper, "processes", side_effect=OSError("ps is gone")):
            self.assertIn("ps is gone", self.helper.not_bare(self.shell))


class BareShellTest(CoordinatorCase):
    """After a restart of the computer hc gives a kept terminal its name back with a shell in it, and no agent."""

    def after_a_restart(self, name: str) -> tuple[Path, str, str]:
        project, root, coordinator = self.coordinated(name)
        self.assertEqual(self.hc("keep", coordinator).returncode, 0)
        os.kill(self.got(coordinator)["pid"], signal.SIGKILL)

        def settled() -> bool:  # for a moment hc does not say what is in front
            facts = self.got(coordinator)
            return facts["argv"][-1] == "-l" and (facts.get("foreground") or {}).get("pid") == facts["pid"]
        self.until(settled, "a shell in its place")
        return project, root, coordinator

    def holder(self, project: Path) -> list[str]:
        name = "coord-" + hashlib.sha256(str(project).encode()).hexdigest()[:6]
        return [t["address"] for t in json.loads(self.hc("ls", "--json").stdout)["terminals"] if t["name"] == name]

    def test_a_bare_shell_gives_its_name_to_a_fresh_coordinator(self):
        project, root, shell = self.after_a_restart("restarted")
        kept = project / "elsewhere"
        kept.mkdir()
        self.hc("label", shell, f"log={kept}")
        self.assertEqual(self.tool(root, "start", "--log", "nowhere/at/all", cwd=project).returncode, 1)
        self.assertEqual(self.holder(project), [shell])  # a start that is refused for something else has ended nothing
        done = self.tool(root, "start", "Go on.", cwd=project)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"{shell} ", done.stdout)
        self.assertIn("only an empty shell", done.stdout)
        fresh = self.holder(project)
        self.assertEqual((len(fresh), self.coordinators(project)), (1, fresh))
        self.assertNotEqual(fresh, [shell])
        self.assertEqual(self.got(shell)["state"], "finished")
        self.assertEqual(self.got(fresh[0])["labels"]["log"], str(kept))  # its log stays where it was
        self.until(lambda: self.inbox(fresh[0]), "its first message")
        self.assertIn(f"already live: {fresh[0]}", self.tool(root, "start", cwd=project).stdout)

    def test_two_starts_over_one_bare_shell_give_one(self):
        project, root, shell = self.after_a_restart("restarted-twice")
        done = []
        threads = [threading.Thread(target=lambda: done.append(self.tool(root, "start", "Go.", cwd=project))) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([d.returncode for d in done], [0, 0, 0], [d.stdout + d.stderr for d in done])
        self.assertEqual(len(self.coordinators(project)), 1)

    def test_a_shell_with_something_in_it_is_left_alone_and_said(self):
        project, root, shell = self.after_a_restart("doubtful")
        self.hc("send", shell, "sleep 300 &")
        children = lambda: subprocess.run(["pgrep", "-P", str(self.got(shell)["pid"])], capture_output=True, text=True).stdout.split()
        self.until(children, "something runs in the background")
        before = self.got(shell)
        for _ in range(2):
            done = self.tool(root, "start", "Go on.", cwd=project)
            self.assertEqual(done.returncode, 1, done.stdout)
            for needed in (shell, "sleep", "Nothing was touched", f"hc read {shell}"):
                self.assertIn(needed, done.stderr)
        self.assertEqual((self.got(shell)["pid"], self.holder(project), self.coordinators(project)), (before["pid"], [shell], []))

    def test_an_agent_that_came_back_without_its_role_is_left_alone(self):
        project, root, shell = self.after_a_restart("resumed")
        self.hc("send", shell, f"{sys.executable} {self.box.home / 'stand-in.py'}")  # somebody starts an agent in that shell by hand
        self.until(lambda: self.status(shell) == "idle", "an agent in it")
        before = self.inbox(shell)
        done = self.tool(root, "start", "Go on.", cwd=project)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("Nothing was touched", done.stderr)
        self.assertEqual((self.status(shell), self.holder(project), self.inbox(shell)), ("idle", [shell], before))

    def test_a_coordinator_that_is_starting_works_or_asks_is_never_taken_for_dead(self):
        project = self.project("alive")
        root = self.root(project, "alive-root")
        self.addCleanup(self.close_all, project)
        (self.box.home / ".zshrc").write_text("sleep 3\n" + self.zshrc)  # its shell is still reading its startup file
        self.addCleanup((self.box.home / ".zshrc").write_text, self.zshrc)
        first = subprocess.Popen([self.script, "start", "Go."], env=dict(self.box.env, HC_TERMINAL_ID=root), cwd=project, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.until(lambda: self.holder(project), "it is starting")
        [starting] = self.holder(project)
        self.until(lambda: (self.got(starting).get("foreground") or {}).get("name") in ("zsh", "sh", "bash", "sleep"), "a shell in front, and no agent yet")
        said = self.tool(root, "start", cwd=project)
        self.assertNotIn("empty shell", said.stdout + said.stderr)
        self.assertEqual(first.wait(60), 0)
        first.stdout.close(), first.stderr.close()
        self.assertEqual(self.holder(project), [starting])
        for key, state in (("d", "done"), ("b", "blocked")):
            self.hc("keys", starting, key)
            self.until(lambda: self.status(starting) == state, state)
            self.assertIn(f"already live: {starting}", self.tool(root, "start", cwd=project).stdout)
        self.assertEqual((self.holder(project), self.got(starting)["state"]), ([starting], "live"))


class DispatchTest(CoordinatorCase):
    """Workers belong to the coordinator. It hears from them, and the root does not."""

    def test_a_worker_is_told_to_report_to_the_coordinator_and_the_root_hears_nothing(self):
        project, root, coordinator = self.coordinated("quiet")
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))
        self.assertEqual((worker["state"], worker["parent"]), ("live", coordinator))
        self.until(lambda: self.inbox(worker["address"]), "the brief")
        self.assertIn(f'reach="hc send {coordinator} when done or stuck"', self.inbox(worker["address"])[0])
        self.by(worker["address"], "send", coordinator, "handoff: done. j3 at 9f8e7d6.")
        self.until(lambda: any("handoff: done" in m for m in self.inbox(coordinator)), "the report")
        self.hc("keys", worker["address"], "b")
        self.until(lambda: any(f"{worker['address']} j3-lamps is blocked (permission)" in m for m in self.inbox(coordinator)), "hc's note")
        self.hc("keys", worker["address"], "y")
        self.hc("kill", worker["address"])
        self.until(lambda: any("j3-lamps exited" in m for m in self.inbox(coordinator)), "hc's note at the end")
        self.never(lambda: self.inbox(root), "the root was told something routine")

    def test_the_root_cannot_go_round_its_coordinator(self):
        project, root, coordinator = self.coordinated("round")
        name = self.got(coordinator)["name"]
        self.refused(self.dispatch(root, "j3-direct", "gameplay-engineer", self.worktree(project, "j3")), "has a coordinator", f"{coordinator} {name}")
        outside = self.box.work / "round-look"  # a folder that is in no project: whose reviewer is it?
        outside.mkdir()
        (outside / "picture-1.png").write_bytes(PNG)
        self.refused(self.dispatch(root, "j3-look", "visual-reviewer", outside), "has a coordinator")
        other = self.dispatch(root, "j3-other", "gameplay-engineer", self.project("round-other"))
        self.assertEqual((other["state"], other["parent"]), ("live", root))  # its other project has none, so there it works as before

    def test_without_a_coordinator_nothing_changes(self):
        project = self.project("before")
        root = self.root(project, "before-root")
        folder = self.worktree(project, "j3")
        first = self.dispatch(root, "j3-lamps", "gameplay-engineer", folder, job=None)
        second = self.dispatch(root, "j3-review", "test-reviewer", folder, job=None)  # not wise, and always allowed until now
        helper = self.dispatch(first["address"], "j3-helper", "playtester", self.worktree(project, "j4"), job=None)
        self.assertEqual([t["state"] for t in (first, second, helper)], ["live"] * 3)


class DuplicateTest(CoordinatorCase):
    """What a coordinator does twice after it lost its context: the launcher stops the second one."""

    def test_a_job_has_one_worker_of_a_kind_and_a_folder_one_worker(self):
        project, _root, coordinator = self.coordinated("dup")
        folder = self.worktree(project, "j3")
        first = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", folder)
        for name, role, where, job, needed in (
                ("j3-lamps-2", "gameplay-engineer", self.worktree(project, "j3b"), "J3", "J3 already has a gameplay-engineer"),
                ("j4-menu", "gameplay-engineer", folder, "J4", "is already at work in"),
                ("j3-tests", "test-reviewer", folder, "J3", "is already at work in")):
            self.refused(self.dispatch(coordinator, name, role, where, job=job), needed, f"{first['address']} j3-lamps")
        self.assertEqual(self.got(first["address"])["state"], "live")
        review = self.dispatch(coordinator, "j3-tests-2", "test-reviewer", self.worktree(project, "j3c"))
        self.assertEqual(review["state"], "live")  # another kind of worker for the same job, in a folder of its own
        self.hc("kill", first["address"])
        self.assertEqual(self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", folder)["state"], "live")  # the first one is gone

    def test_of_two_started_at_the_same_moment_the_later_one_gives_way(self):
        project, _root, coordinator = self.coordinated("twice")
        folders, came = [self.worktree(project, name) for name in ("one", "two", "other")], []
        starts = [threading.Thread(target=lambda n=n: came.append(self.dispatch(coordinator, f"j3-{n}", "gameplay-engineer", folders[n]))) for n in (0, 1)]
        for start in starts:
            start.start()
        for start in starts:
            start.join()
        self.assertEqual(sorted(one["state"] for one in came), ["finished", "live"])  # never both, and never neither
        first = next(one["address"] for one in came if one["state"] == "live")
        second = self.dispatch(coordinator, "j4-other", "gameplay-engineer", folders[2], job="J4")["address"]
        self.hc("label", second, "job=J3")  # now both are there, whatever the timing was
        self.assertEqual(self.tool(None, "check", first).returncode, 0)
        done = self.tool(None, "check", second)
        self.assertEqual(done.returncode, 1)
        self.assertIn(f"J3 already has a gameplay-engineer: {first}", done.stderr)

    def test_the_same_job_number_in_another_project_is_another_job(self):
        project, _root, coordinator = self.coordinated("numbers")
        other, _root, second = self.coordinated("numbers-two")
        self.assertEqual(self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["state"], "live")
        self.assertEqual(self.dispatch(second, "j3-page", "gameplay-engineer", self.worktree(other, "j3"))["state"], "live")

    def test_a_worker_without_its_job_number_is_not_started(self):
        project, _root, coordinator = self.coordinated("nameless")
        self.refused(self.dispatch(coordinator, "lamps", "gameplay-engineer", self.worktree(project, "j3"), job=None), "--label job=J")


class BlindTest(CoordinatorCase):
    """A reviewer that must know nothing is told nothing, and gets a folder that says nothing."""
    question = "Image: {}/picture-1.png. What do you see? Report with hc send."

    def look(self, coordinator: str, name: str, folder: Path) -> dict:
        return self.dispatch(coordinator, name, "visual-reviewer", folder, job="J9", task=self.question.format(folder))

    def clean(self, name: str) -> Path:
        folder = self.box.work / name
        folder.mkdir()
        (folder / "picture-1.png").write_bytes(PNG)
        return folder

    def say(self, project: Path, *lines: str) -> None:
        with self.log_of(project).open("a") as log:
            log.write("".join(line + "\n" for line in lines))

    def test_two_fresh_reviewers_get_the_role_and_the_question_and_no_word_of_the_project(self):
        project, _root, coordinator = self.coordinated("secret-marlin")
        body = (self.box.templates / "visual-reviewer.md").read_text().split("\n---\n", 1)[1]
        name = self.got(coordinator)["name"]
        for number in ("1", "2"):  # the same role and job twice is right for these, and only for these
            folder = self.clean(f"look-{number}")
            seen = self.look(coordinator, f"j9-look-{number}", folder)
            self.assertEqual(seen["state"], "live")
            self.until(lambda: self.inbox(seen["address"]), "the question")
            told = self.inbox(seen["address"])[0]
            tag, rest = re.fullmatch(r"(<hc [^>]*>)(.+)</hc>", told, re.S).groups()
            self.assertEqual(tag, f'<hc from="{coordinator} {name}" reach="hc send {coordinator} when done or stuck">')
            self.assertEqual(rest.split(), (body + self.question.format(folder)).split())
            for word in ("secret", "marlin", "coordinator"):
                self.assertNotIn(word, told.lower())
            self.assertEqual(seen["labels"], {"job": "J9"})

    def test_a_folder_that_could_tell_it_something_is_refused(self):
        project, _root, coordinator = self.coordinated("open")
        inside = project / "look"
        inside.mkdir()
        (inside / "picture-1.png").write_bytes(PNG)
        self.refused(self.look(coordinator, "j9-inside", inside), "outside every project")
        notes = self.clean("look-notes")
        (notes / "brief.md").write_text("it should look like the Marlin")
        self.refused(self.look(coordinator, "j9-notes", notes), "nothing but its pictures", "brief.md")
        used = self.clean("look-used")
        (used / "picture-1.review.md").write_text("another reviewer's answer")
        self.refused(self.look(coordinator, "j9-used", used), "picture-1.review.md")
        empty = self.box.work / "look-empty"
        empty.mkdir()
        self.refused(self.look(coordinator, "j9-empty", empty), "no picture")
        labelled = self.clean("look-labelled")
        self.refused(self.dispatch(coordinator, "j9-label", "visual-reviewer", labelled, "--label", "subject=Marlin", job="J9",
                                   task=self.question.format(labelled)), "it can read its own labels", "subject")


    def test_where_herdr_shows_it_is_accepted_when_it_names_nothing_and_refused_when_it_names_something(self):
        project, _root, coordinator = self.coordinated("coral-marlin")
        chief = self.got(coordinator)["name"]
        neutral = f"root / {chief}"

        def looks(name: str, where: str | None, *options: str) -> dict:
            folder = self.clean(name)
            return self.dispatch(coordinator, f"j9-{name}", "visual-reviewer", folder, *(["--label", f"where={where}"] if where else []), *options,
                                 job="J9", task=self.question.format(folder))
        self.refused(looks("unnamed", neutral), "gives J9 no subject", "J9 subject · ")  # nobody could tell
        self.say(project, "J9 subject · Nettle", "J8 subject · Thistle")
        self.assertEqual(looks("neutral", neutral)["labels"], {"job": "J9", "where": neutral})
        self.assertEqual(looks("number", "root / 7")["state"], "live")
        self.refused(looks("the-project", "root / Marlin 2"), "names the project", '"marlin"')
        self.refused(looks("the-subject", "nettles / 1"), "names J9 or its subject", '"nettle"')
        self.refused(looks("another-label", neutral, "--label", "subject=x"), "it can read its own labels: subject")
        # not there yet: hc shows a terminal without a tab of its own where whoever started it is
        self.assertEqual(self.by(coordinator, "label", coordinator, "where=root / nettle lamps").returncode, 0)
        self.refused(looks("not-yet", None), "names J9 or its subject", '"nettle"')
        self.assertEqual(self.by(coordinator, "label", coordinator, f"where={neutral}").returncode, 0)
        self.assertEqual(looks("not-yet-neutral", None)["state"], "live")

    def test_a_label_that_comes_late_and_names_something_ends_the_reviewer_and_the_coordinator_hears_why(self):
        project, _root, coordinator = self.coordinated("late-marlin")
        self.say(project, "J9 subject · Nettle")
        readers = [self.look(coordinator, f"j9-{name}", self.clean(name))["address"] for name in ("late-1", "late-2", "late-3")]
        for reader in readers:
            self.until(lambda: self.inbox(reader), "the question")
            self.assertEqual(self.by(coordinator, "label", reader, f"where=root / {self.got(coordinator)['name']}", "herdr.seen=1", "herdr.tab=tb19").returncode, 0)
        self.never(lambda: any(self.got(reader)["state"] != "live" for reader in readers), "one was stopped for a label that says nothing")
        for reader, label, needed in ((readers[0], "where=root / the Nettle", '"nettle"'), (readers[1], "subject=x", "subject")):
            self.assertEqual(self.by(coordinator, "label", reader, label).returncode, 0)
            self.until(lambda: self.got(reader)["state"] == "finished", "it was stopped")
            self.until(lambda: any("not blind" in text for text in self.inbox(coordinator)), "the coordinator hears of it")
            said = next(text for text in self.inbox(coordinator) if "not blind" in text and reader in text)
            self.assertIn(needed, said)
            (self.box.home / f"got-{coordinator}.jsonl").unlink()
        self.assertEqual(self.got(readers[2])["state"], "live")

    def test_nothing_stays_behind_when_the_reviewer_or_hc_itself_has_ended(self):
        def guards(address: str) -> str:
            return subprocess.run(["pgrep", "-f", f"^[^ ]+ -I -B {re.escape(self.script)} guard {address}$"], capture_output=True, text=True).stdout
        _project, _root, coordinator = self.coordinated("tidy")
        first, second = (self.look(coordinator, f"j9-{name}", self.clean(name))["address"] for name in ("tidy-1", "tidy-2"))
        self.assertTrue(guards(first) and guards(second))
        self.hc("kill", first)
        self.until(lambda: not guards(first), "its guard ended with it")
        self.assertTrue(guards(second))
        self.hc("server", "stop")
        self.until(lambda: not guards(second), "its guard ended with hc")
        sockets = list(Path(self.run_dir).rglob("*.sock"))
        time.sleep(2)
        self.assertFalse([s for s in sockets if subprocess.run(["lsof", "-t", str(s)], capture_output=True, text=True).stdout], "hc was started again")

    def test_what_counts_as_a_name(self):
        loader = importlib.machinery.SourceFileLoader("coordinator_helper", str(SRC / "bin" / "coordinator"))
        helper = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        self.addCleanup(setattr, sys, "dont_write_bytecode", sys.dont_write_bytecode)
        sys.dont_write_bytecode = True
        loader.exec_module(helper)
        for where, name, word in (("root / marlin", "secret-marlin", "marlin"), ("Secret Marlin / 2", "secretmarlin", "secret"), ("root / secretmarlin", "Secret Marlin", "secret"),
                                  ("sea / marl", "marlin", "marl"), ("root / CITROËN", "citroen", "citroen"), ("root / myapp", "my-app", "myapp"), ("the bee / 1", "Bee", "bee"),
                                  ("root / thistle", "j3-thistle-145", "thistle"), ("root / 145", "j3-thistle-145", "145"),
                                  ("root / 7", "Stage 7", None), ("root / j3", "j3-nettle-lamps", None), ("root / beech", "Bee", None), ("root / 1", "secret-marlin", None)):
            self.assertEqual(helper.named_in(where, name), word, (where, name))
        log = ["J3 dispatched · j3-nettle-lamps (t4d) · vehicle-artist · /path/x", "J3 dispatched · j3-look-1 (t5) · visual-reviewer · /path/y", "J3 subject · Nettle",
               "J3 r1 result · stage: branch · what: x · subject: Rear lamps · tell: ready", "J33 subject · Thistle", "J4 subject · Gorse",
               "J5 dispatched · j5-menu (t6) · ui-ux-designer · /path/z"]
        self.assertEqual(helper.names_of("J3", log, "visual-reviewer"), ["Nettle", "Rear lamps", "j3-nettle-lamps"])
        self.assertEqual(helper.names_of("J5", log, "visual-reviewer"), [])


RESULT = ("{key} result · stage: branch (j3-lamps at 9f8e7d6, not merged) · what: the lamps match the sheet · see: docs/compare.png · "
          "needs you: D2, keep the amber band? I would · next: join it · subject: Nettle · tell: {tell}")


class UpTest(CoordinatorCase):
    """What goes up to the root is a line that is in the log, if it is one for the root, and once."""

    def write(self, project: Path, *lines: str) -> None:
        with self.log_of(project).open("a") as log:
            log.write("".join(line + "\n" for line in lines))

    def up(self, coordinator: str, *args: str) -> subprocess.CompletedProcess:
        return self.tool(coordinator, "to-root", *args)

    def test_a_decision_goes_up_once_and_the_log_says_so(self):
        project, root, coordinator = self.coordinated("up")
        self.write(project, RESULT.format(key="J3 r1", tell="decide"))
        done = self.up(coordinator, "J3", "r1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.until(lambda: self.inbox(root), "the message")
        for needed in ("J3 r1", "decide", "Nettle", "the lamps match the sheet", "D2, keep the amber band? I would", "docs/compare.png",
                       str(self.log_of(project).parent)):
            self.assertIn(needed, self.inbox(root)[0])
        self.assertRegex(self.log_of(project).read_text().splitlines()[-1], rf"^J3 r1 sent to root · {root} · \d\d? [A-Z][a-z]+ \d\d:\d\d$")
        again = self.up(coordinator, "J3", "r1")  # after a compaction it would do it again
        self.assertEqual(again.returncode, 1)
        self.assertIn("J3 r1 was sent", again.stderr)
        self.never(lambda: len(self.inbox(root)) > 1, "the same decision twice")

    def test_what_is_not_for_the_root_stays_in_the_log(self):
        project, root, coordinator = self.coordinated("down")
        self.write(project, *(RESULT.format(key=f"J{n} r1", tell=word) for n, word in ((3, "ready"), (4, "history"), (5, "issue"), (6, "decide"))),
                   'J6 r1 decision · "yes, keep it" (the person, 29 Dec 17:00)', "J7 blocked · needs a font licence", "J7 resumed · the person bought it",
                   "D2 asked · Nettle · keep the amber band? · from: J3", 'D2 decided · "keep it" (the person, 29 Dec)', "J8 dispatched · j8-menu",
                   "P2 asked · Nettle · drive it in rain · from: J3", 'P2 tried · "I can see them" (the person, 29 Dec)')
        before = self.log_of(project).read_text()
        for key, why in (("J3 r1", "tell: ready"), ("J4 r1", "tell: history"), ("J5 r1", "tell: issue"), ("J6 r1", "J6 r1 decision"), ("J7", "J7 resumed"),
                         ("D2", "D2 decided"), ("P2", "P2 tried"), ("J8", "no line"), ("J9 r1", "no line")):
            done = self.up(coordinator, *key.split())
            self.assertEqual(done.returncode, 1, key)
            self.assertIn(why, done.stderr, key)
        self.assertEqual(self.up(coordinator, "J3 is going well").returncode, 1)  # not a line in the log
        self.assertEqual(self.log_of(project).read_text(), before)
        for who in (root, self.dispatch(coordinator, "j8-menu", "gameplay-engineer", self.worktree(project, "j8"), job="J8")["address"]):
            self.assertIn("only the coordinator", self.up(who, "J3", "r1").stderr)
        self.never(lambda: self.inbox(root), "the root was told something that is not for it")

    def test_several_go_in_one_message_and_the_newest_line_counts(self):
        project, root, coordinator = self.coordinated("several")
        self.write(project, RESULT.format(key="J4 r1", tell="history"), "J4 r1 tell · decide · P2 is still open",
                   "J3 blocked · an old question", "J3 resumed · settled", "J3 blocked · asks to delete art/old/ · needs: the person's yes or no",
                   "D5 asked · Nettle · how wide is the band? I would keep 12 mm · from: J3", "P7 asked · Kestrel · does it pull well from 40? · from: J8")
        done = self.up(coordinator, "J3", "D5", "P7", "J4", "r1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.until(lambda: self.inbox(root), "the message")
        for needed in ("asks to delete art/old/", "how wide is the band? I would keep 12 mm", "does it pull well from 40?", "the lamps match the sheet"):
            self.assertIn(needed, self.inbox(root)[0])
        self.assertNotIn("an old question", self.inbox(root)[0])
        self.assertEqual([l.split(" · ")[0] for l in self.log_of(project).read_text().splitlines()[-4:]],
                         ["J3 sent to root", "D5 sent to root", "P7 sent to root", "J4 r1 sent to root"])
        self.write(project, "J3 resumed · the person said no", "J3 blocked · asks to delete art/new/")  # another question is news again
        self.assertEqual(self.up(coordinator, "J3").returncode, 0)

    def test_a_question_that_was_put_off_stays_down_until_the_log_says_it_is_open_again(self):
        project, root, coordinator = self.coordinated("later")
        said = '"not now" (the person, 29 Dec 10:20)'
        self.write(project, *(f"{number} asked · Nettle · {what} · from: J3" for number, what in (
                       ("D2", "the name of the second stage"), ("D4", "which engine?"), ("D5", "how wide is the band?"), ("D9", "the band again"), ("P1", "drive it in rain"))),
                   "D2 waits · J16's three names", 'D4 decided · "the six" (the person, 29 Dec 10:20)', f"D4 reopened · {said}",
                   f"D5 deferred · {said} · back: when J8 hands off", "D9 same as D5", f"P1 skipped · {said}")
        before = self.log_of(project).read_text()
        for key, why in (("D2", "D2 waits"), ("D4", "D4 reopened"), ("D5", "D5 deferred"), ("D9", "D9 same as D5"), ("P1", "P1 skipped")):
            done = self.up(coordinator, key)
            self.assertEqual(done.returncode, 1, key)
            self.assertIn(why, done.stderr, key)
        self.assertEqual(self.log_of(project).read_text(), before)
        self.assertEqual(self.tool(coordinator, "log", "D5 open · J8 has handed off", "D2 open · J16's three names are there").returncode, 0)
        self.assertEqual(self.up(coordinator, "D5", "D2").returncode, 0)
        self.until(lambda: self.inbox(root), "the message")
        for needed in ("how wide is the band?", "J8 has handed off", "the name of the second stage", "J16's three names are there"):
            self.assertIn(needed, self.inbox(root)[0])
        self.assertIn("was sent", self.up(coordinator, "D5").stderr)

    def test_what_could_not_be_delivered_is_not_written_down_as_sent(self):
        project, root, coordinator = self.coordinated("busy")
        self.write(project, "D5 asked · Nettle · how wide is the band? · from: J3")
        before = self.log_of(project).read_text()
        self.hc("keys", root, "b")  # the root has a permission question of its own on its screen
        self.until(lambda: self.status(root) == "blocked", "the root is blocked")
        done = self.up(coordinator, "D5")
        self.assertEqual(done.returncode, 1)
        self.assertIn("not delivered", done.stderr)
        self.assertEqual(self.log_of(project).read_text(), before)
        self.hc("keys", root, "y")
        self.until(lambda: self.status(root) == "working", "the root goes on")
        self.assertEqual(self.up(coordinator, "D5").returncode, 0)
        self.until(lambda: any("how wide is the band?" in m for m in self.inbox(root)), "delivered now")

    def test_a_summary_goes_with_the_question_that_asked_for_it(self):
        project, root, coordinator = self.coordinated("asked")
        before = self.log_of(project).read_text()
        done = self.up(coordinator, "--asked", "how far are the lamps?", "J3 has handed in, and its blind review is running.")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.until(lambda: self.inbox(root), "the answer")
        self.assertIn('You asked: "how far are the lamps?" J3 has handed in, and its blind review is running.', self.inbox(root)[0])
        self.assertEqual(self.log_of(project).read_text(), before)
        self.assertEqual(self.up(coordinator, "--asked", " ", "All is well.").returncode, 1)
        self.never(lambda: len(self.inbox(root)) > 1, "a summary nobody asked for")

    def test_a_summary_is_two_lines_at_most_and_the_rest_goes_in_the_log(self):
        project, root, coordinator = self.coordinated("short")
        before, asked, room = self.log_of(project).read_text(), "how far?", 240 - len('You asked: "how far?" ')
        report = "\n".join(f"Summary · how far? · point {n}" for n in range(28))
        for what, question, answer in (("a report", asked, report), ("three short lines", asked, "a\nb\nc"), ("one very long line", asked, "x" * (room + 1)),
                                       ("a second line that wraps", asked, "a\n" + "x" * 121), ("other line breaks", asked, "a\vb\u2028c"),
                                       ("empty lines between", asked, "a\n\nb"), ("a long question", "why? " * 60, "Because.")):
            done = self.up(coordinator, "--asked", question, answer)
            self.assertEqual(done.returncode, 1, what)
            for needed in ("two lines", "Nothing was sent", "in the log", "Summary · "):
                self.assertIn(needed, done.stderr, what)
        self.assertEqual(self.log_of(project).read_text(), before)
        self.never(lambda: self.inbox(root), "a long summary in the root's conversation")
        self.assertEqual(self.tool(coordinator, "log", report).returncode, 0)  # what the refusal says to do
        self.assertEqual(self.log_of(project).read_text(), f"{before}{report}\n")
        for n, answer in enumerate(("J3 has handed in.\nThe rest is in the log.", "x" * room), 1):
            done = self.up(coordinator, "--asked", asked, answer)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.until(lambda: len(self.inbox(root)) == n, "a short answer")
            self.assertIn(answer, self.inbox(root)[-1])
        long = f"D5 asked · Nettle · how wide is the band? {'It covers the housing. ' * 30}· from: J3"  # a decision goes up as it is
        self.write(project, long)
        self.assertEqual(self.up(coordinator, "D5").returncode, 0)
        self.until(lambda: any(long in m for m in self.inbox(root)), "the whole question")


class UsageTest(CoordinatorCase):
    """Before a new job: how much of the week is used on the account that the coordinator runs on. The command is the profile's own, as it
    stands, and what it finds is a stand-in for the plugin's script. No figure is never a reason to hold, and never passes for one."""

    def says(self, version: str, printed: str) -> None:
        """What that version of the plugin prints when it is asked for its reading as JSON."""
        plugins = self.box.home / ".claude" / "plugins"
        self.addCleanup(shutil.rmtree, plugins, ignore_errors=True)
        script = plugins / "cache" / "a-shop" / "usage-guard" / version / "scripts" / "usage-guard-check"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(f'#!/bin/sh\n[ "$*" = --json ] && printf %s {shlex.quote(printed)}\n')
        script.chmod(0o755)

    @staticmethod
    def reading(pct: object, age: object = 126, turns: object = 3 * 86400, **more) -> str:
        week = {"status": "known", "pct": pct, "resets_at": int(time.time()) + turns if isinstance(turns, int) else turns}
        return json.dumps({"five_hour": {"status": "missing", "pct": None}, "seven_day": week, "age_secs": age, **more})

    def usage(self, terminal: str) -> str:
        done = self.tool(terminal, "usage")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout

    def test_from_85_per_cent_new_jobs_are_held_and_below_it_they_go_on(self):
        _project, _root, coordinator = self.coordinated("week")
        turns = time.strftime("%H:%M", time.localtime(time.time() + 3 * 86400))
        for pct in (0, 67, 84.9):
            self.says("0.6.1", self.reading(pct))
            said = self.usage(coordinator)
            self.assertIn(f"{pct}% of the week used", said)
            self.assertIn("new jobs go on", said)
            self.assertNotIn("hold", said.lower())
        for pct in (85, 86.4, 100):
            self.says("0.6.1", self.reading(pct))
            said = self.usage(coordinator)
            for needed in (f"{pct}% of the week used", "hold new jobs", "let the running ones finish", f"\nUsage held · {pct}% of the week used · until "):
                self.assertIn(needed, said)
            self.assertRegex(said, rf"until [A-Z][a-z]+ \d+ [A-Z][a-z]+ {turns[:2]}:\d\d")
            self.assertNotIn("go on", said)

    def test_a_figure_that_only_stayed_the_same_for_a_while_still_counts(self):
        _project, _root, coordinator = self.coordinated("same")  # the plugin counts from the last change, and a week moves slowly
        self.says("0.6.1", self.reading(86, age=3500, stale=True, level="unknown"))
        self.assertIn("hold new jobs", self.usage(coordinator))

    def test_what_cannot_be_read_is_unknown_and_holds_nothing(self):
        _project, _root, coordinator = self.coordinated("blank")
        unread = {"no plugin": None, "nothing": "", "words": "usage-guard: jq is required", "a list": "[90]", "no week": '{"age_secs": 5}', "null": "null",
                  "no figure": self.reading(None), "a word for a figure": self.reading("90"), "true": self.reading(True), "less than none": self.reading(-1),
                  "not a number": self.reading(float("nan")), "too old": self.reading(90, age=3601), "from the future": self.reading(90, age=-5),
                  "no age": self.reading(90, age=None), "a week that is over": self.reading(90, turns=-60), "no end of the week": self.reading(90, turns=None),
                  "an end nobody sees": self.reading(90, turns=10 ** 18)}
        for what, printed in unread.items():
            if printed is not None:
                self.says("0.6.1", printed)
            said = self.usage(coordinator)
            self.assertTrue(said.startswith("unknown: "), f"{what}: {said}")
            for needed in ("New jobs go on", "once in the log", "A hold that is in the log stays"):
                self.assertIn(needed, said, what)
            self.assertNotIn("Usage held", said, what)
            self.assertNotIn("% of the week", said, what)

    def test_the_reading_outlives_an_update_of_the_plugin(self):
        _project, _root, coordinator = self.coordinated("update")
        self.says("0.9.0", self.reading(10))
        self.assertIn("10% of the week used", self.usage(coordinator))
        self.says("0.10.0", self.reading(90))  # the newest, and not the last by its letters
        self.assertIn("90% of the week used", self.usage(coordinator))
        shutil.rmtree(self.box.home / ".claude" / "plugins" / "cache" / "a-shop" / "usage-guard" / "0.9.0")
        self.assertIn("90% of the week used", self.usage(coordinator))

    def test_another_account_or_agent_program_is_never_given_this_ones_figure(self):
        self.says("0.6.1", self.reading(90))
        project = self.project("other")
        root = self.root(project, "other-root")
        self.addCleanup(self.close_all, project)
        self.assertEqual(self.tool(root, "start", "Go.", "--launcher", "astra-high", cwd=project).returncode, 0)
        coordinator = self.coordinators(project)[0]
        self.until(lambda: self.inbox(coordinator), "its first message")
        self.assertIn("unknown: the profile names no command that reads it for codexjj", self.usage(coordinator))
        for who in (root, self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]):
            self.assertTrue(self.usage(who).startswith("unknown: "))

    def test_a_hold_goes_up_once_and_only_the_root_writes_the_persons_word_about_it(self):
        project, root, coordinator = self.coordinated("held")
        held = "Usage held · {}% of the week used · until Fri 1 Jan 10:00, or the person's word · held: {}"
        self.assertIn('no line "Usage held', self.tool(coordinator, "to-root", "Usage").stderr)
        self.assertEqual(self.tool(coordinator, "log", held.format(86, "J7")).returncode, 0)
        done = self.tool(coordinator, "to-root", "Usage")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.until(lambda: self.inbox(root), "the message")
        self.assertIn(held.format(86, "J7"), self.inbox(root)[0])
        self.assertRegex(self.log_of(project).read_text().splitlines()[-1], rf"^Usage sent to root · {root} · ")
        self.assertEqual(self.tool(coordinator, "log", held.format(87, "J7, J8")).returncode, 0)  # one more job waits: the same hold
        self.assertIn("Usage was sent", self.tool(coordinator, "to-root", "Usage").stderr)
        word = 'Usage decided · "start J7 anyway" (the person, 31 Dec 09:10)'
        self.assertIn("only the root writes", self.tool(coordinator, "log", word).stderr)
        self.assertEqual(self.tool(root, "log", word, cwd=project).returncode, 0)
        self.assertIn("does not wait for the root now", self.tool(coordinator, "to-root", "Usage").stderr)
        self.assertEqual(self.tool(coordinator, "log", "Usage goes on · the week has turned over", held.format(85, "J30")).returncode, 0)
        self.assertEqual(self.tool(coordinator, "to-root", "Usage").returncode, 0)  # another week, another hold
        self.until(lambda: len(self.inbox(root)) == 2, "the second hold")
        self.assertIn("J30", self.inbox(root)[1])


class TwoWritersTest(CoordinatorCase):
    """The log has two writers. What the person was shown and what they said is written by the root alone."""

    def test_the_coordinator_cannot_write_what_only_the_root_knows(self):
        project, root, coordinator = self.coordinated("writers")
        before = self.log_of(project).read_text()
        for line in ("J3 r1 reported · 29 Dec 17:40", 'J3 r1 read · "read J3" (the person, 29 Dec 18:20)', 'J3 r1 decision · "yes" (the person, 29 Dec)',
                     'J3 decision · "yes" (the person, 29 Dec)', 'D2 decided · "keep it" (the person, 29 Dec)', 'J4 closed · t9\nJ3 r1 read · "all" (the person, 29 Dec)',
                     'P4 tried · "they read well" (the person, 29 Dec)', 'P4 decided · "let it go" (the person, 29 Dec)', 'D6 skipped · "not now" (the person, 29 Dec)',
                     'D6 deferred · "after the weekend" (the person, 29 Dec) · back: 2027-01-04', 'D4 reopened · "go back to D4" (the person, 29 Dec)'):
            done = self.tool(coordinator, "log", "J3 subject · Nettle", line)
            self.assertEqual(done.returncode, 1, line)
            self.assertIn("the root writes", done.stderr)
        self.assertEqual(self.log_of(project).read_text(), before)  # not the good line beside it either
        self.assertEqual(self.tool(root, "log", "J3 r1 reported · 29 Dec 17:40", cwd=project).returncode, 0)
        self.assertEqual(self.log_of(project).read_text(), before + "J3 r1 reported · 29 Dec 17:40\n")

    def test_work_that_waits_for_the_persons_answer_is_not_released_without_it(self):
        project, root, coordinator = self.coordinated("holds")
        waits = "{} waits for {} · decision: {} · source: docs/a.md · needs: it is built · released by: root, here and by hc send · now: tools · held: the rest"
        self.assertEqual(self.tool(coordinator, "log", "D5 asked · Kestrel · which engine? I would take the flat six · from: J8",
                                   waits.format("J9", "J8", "D5, which engine the Kestrel has (the person)"), waits.format("J4", "J3", "none")).returncode, 0)
        before, release = self.log_of(project).read_text(), "J8 released v1 · docs/a.md v1 at 7c6b5a4 · evidence opened by root · told J9"
        for line in (release, "J9 released · they said as much in passing"):
            done = self.tool(coordinator, "log", line)
            self.assertEqual(done.returncode, 1, line)
            self.assertIn("J9 waits for D5", done.stderr)
        self.assertEqual(self.log_of(project).read_text(), before)
        self.assertEqual(self.tool(coordinator, "log", "J3 released v1 · docs/a.md v1 at 1a2b3c4 · told J4",  # nothing there is the person's
                                   waits.format("J10", "J8", "none"), release.replace("J9", "J10")).returncode, 0)
        self.tool(root, "log", "D5 decided · the flat six, I think", cwd=project)
        self.assertEqual(self.tool(coordinator, "log", release).returncode, 1)  # the root's view is not the person's answer
        self.tool(root, "log", 'D5 decided · "the flat six" (the person, 29 Dec 18:00)', cwd=project)
        self.assertEqual(self.tool(coordinator, "log", release).returncode, 0)
        self.assertEqual(self.tool(coordinator, "log", "D5 asked · Kestrel · the flat six does not fit. The four? · from: J8").returncode, 0)
        self.assertEqual(self.tool(coordinator, "log", release.replace("v1", "v2")).returncode, 1)  # it is open again

    def test_a_hold_follows_what_a_guided_review_wrote_last(self):
        project, root, coordinator = self.coordinated("review-holds")
        self.assertEqual(self.tool(coordinator, "log", "D5 asked · Kestrel · which engine? · from: J8", "P4 asked · Kestrel · drive it · from: J8", "D9 asked · Kestrel · the six or the four? · from: J7",
                                   *(f"{job} waits for J8 · decision: {number}, the person's · source: docs/a.md · needs: it is built · released by: root · now: tools · held: the rest"
                                     for job, number in (("J9", "D5"), ("J10", "P4"), ("J11", "D9")))).returncode, 0)

        def held() -> list[str]:
            return [job for job in ("J9", "J10", "J11") if self.tool(coordinator, "log", f"J8 released v1 · docs/a.md v1 at 7c6b5a4 · told {job}").returncode]
        self.assertEqual(held(), ["J9", "J10", "J11"])
        words = '"{}" (the person, 29 Dec 18:00)'.format
        for line, still in ((f"D5 decided · {words('the six')} · covers: the engine · not: the release", ["J10", "J11"]),
                            ("D9 same as D5", ["J10"]),  # one question with two numbers, and one answer
                            (f"P4 skipped · {words('not now')}", ["J10"]), (f"P4 tried · {words('it pulls well')}", []),
                            (f"D5 reopened · {words('go back to D5')}", ["J9", "J11"]), (f"D5 decided · {words('the four')}", []),
                            (f"D5 deferred · {words('after the weekend')} · back: 2027-01-04", ["J9", "J11"])):
            self.assertEqual(self.tool(root, "log", line, cwd=project).returncode, 0, line)
            self.assertEqual(held(), still, line)

    def test_log_names_the_file_and_never_starts_one_in_a_strangers_folder(self):
        project, root, chief = self.coordinated("destinations")
        work = self.worktree(project, "side")
        stranger = self.project("unrelated")
        target = self.log_of(project)
        for cwd in (project, work, project.parent, stranger):
            for who in (root, chief):
                line = f"J3 subject · {who} {cwd.name}"
                done = self.tool(who, "log", line, cwd=cwd)
                if who == root and cwd in (project.parent, stranger):
                    self.assertEqual(done.returncode, 1)
                    self.assertIn("--project DIR", done.stderr)
                    self.assertNotIn(line, target.read_text())
                else:
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertIn(str(target), done.stdout)
                    self.assertEqual(target.read_text().splitlines()[-1], line)
            self.assertFalse((cwd / target.name).exists())
        self.assertEqual(self.log_of(stranger).read_text(), "the run starts\n")
        self.assertIn("no project", self.tool(None, "log", "J5 closed", cwd=project.parent).stderr)
        self.assertIn(str(target), self.tool(root, "log", "--project", str(work), "J6 closed", cwd=stranger).stdout)
        self.assertFalse((project.parent / target.name).exists())

    def test_lines_go_to_todays_log_beside_the_earlier_ones(self):
        project = self.project("days")
        yesterday = self.log_of(project).with_name("worker-log-2026-01-02.md")
        self.log_of(project).rename(yesterday)
        yesterday.write_text("J3 dispatched · j3-lamps")  # and no line break at its end
        root = self.root(project, "days-root")
        self.addCleanup(self.close_all, project)
        self.assertIn(str(yesterday.parent), self.tool(root, "start", "Go.", cwd=project).stdout)
        coordinator = self.coordinators(project)[0]
        self.assertEqual(self.tool(coordinator, "log", "J3 subject · Nettle", "J3 closed · t4").returncode, 0)
        self.assertEqual(self.log_of(project).read_text(), "J3 subject · Nettle\nJ3 closed · t4\n")
        self.assertEqual(yesterday.read_text(), "J3 dispatched · j3-lamps")
        self.log_of(project).write_text("J3 subject · Nettle")
        self.assertEqual(self.tool(coordinator, "log", "J3 closed · t4").returncode, 0)
        self.assertEqual(self.log_of(project).read_text(), "J3 subject · Nettle\nJ3 closed · t4\n")  # never glued to the line before

    def test_it_waits_for_the_panel_that_has_the_log_locked(self):
        project, _root, coordinator = self.coordinated("locked")
        before = self.log_of(project).read_text()
        with self.log_of(project).open("a") as log:
            fcntl.flock(log, fcntl.LOCK_EX)  # the panel holds it from its last look at a result until its `read` line is in
            writer = subprocess.Popen([self.script, "log", "J3 r1 tell · issue · the lamps vanish in fog"],
                                      env=dict(self.box.env, HC_TERMINAL_ID=coordinator), cwd=self.box.work)
            time.sleep(1.5)
            self.assertEqual(self.log_of(project).read_text(), before)
        self.assertEqual(writer.wait(10), 0)
        self.assertEqual(self.log_of(project).read_text(), before + "J3 r1 tell · issue · the lamps vanish in fog\n")

    def test_with_logs_in_two_places_the_root_says_which(self):
        project = self.project("places")
        (project / "worker-log-2026-01-02.md").write_text("J1 dispatched\n")
        root = self.root(project, "places-root")
        self.addCleanup(self.close_all, project)
        done = self.tool(root, "start", "Go.", cwd=project)
        self.assertEqual(done.returncode, 1)
        self.assertIn("--log", done.stderr)
        self.assertEqual(self.coordinators(project), [])
        self.assertEqual(self.tool(root, "start", "--log", str(project), "Go.", cwd=project).returncode, 0)
        coordinator = self.coordinators(project)[0]
        self.assertEqual(self.tool(coordinator, "log", "J1 closed · t4").returncode, 0)
        self.assertEqual((project / self.log_of(project).name).read_text(), "J1 closed · t4\n")


class DiscussedTest(CoordinatorCase):
    """The root closes what the person talked through, with their words, and nothing else comes off the list by it."""
    RESULT = "{} result · stage: branch · what: a change · see: docs/a.png · needs you: {} · next: join it · subject: {} · tell: {}"

    def told(self, project: Path, key: str, needs: str = "nothing", subject: str = "Nettle", tell: str = "ready", posted: bool = True) -> None:
        self.add(project, self.RESULT.format(key, needs, subject, tell), *([f"{key} reported · 29 Dec 17:40"] if posted else []))

    def add(self, project: Path, *lines: str) -> None:
        with self.log_of(project).open("a") as log:
            log.write("".join(f"{line}\n" for line in lines))

    def added(self, project: Path, root: str, *args: str, code: int = 0) -> tuple[list[str], str]:
        """The lines that the command wrote, without the time in them, and what it said."""
        before = self.log_of(project).read_text()
        done = self.tool(root, "discussed", *args, cwd=project)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        after = self.log_of(project).read_text()
        self.assertTrue(after.startswith(before))
        return re.sub(r"\(the person, \d+ \w{3} \d\d:\d\d\)", "(the person, NOW)", after[len(before):]).splitlines(), done.stdout + done.stderr

    def unread(self, project: Path) -> list[str]:
        command = re.search(r"```sh\n(awk .+?)```", (SRC / "agent.md").read_text(), re.S)[1]
        done = subprocess.run(["sh", "-c", command], cwd=project, capture_output=True, text=True, timeout=30)
        return re.findall(r"^UNREAD \S+ (J\d+ r\d+)", done.stdout, re.M)

    def test_it_closes_what_was_discussed_and_what_that_replaced_and_says_so(self):
        project = self.project("talk")
        root = self.root(project, "talk-root")  # with or without a coordinator
        for key, subject in (("J2 r1", "Nettle"), ("J3 r1", "Nettle"), ("J3 r2", "Nettle"), ("J8 r1", "Menus"), ("J9 r1", "Sound"), ("J10 r1", "Nettle")):
            self.told(project, key, subject=subject)
        lines, said = self.added(project, root, "J3", "r2,", "J8", "the lamps are fine,\n and so is the menu", "--replaced", "J3 r1")
        self.assertEqual(lines, ['J3 r2 tell · history · discussed · "the lamps are fine, and so is the menu" (the person, NOW)',
                                 'J8 r1 tell · history · discussed · "the lamps are fine, and so is the menu" (the person, NOW)', "J3 r1 tell · history · superseded by J3 r2"])
        for needed in ("Closed: J3 r2, discussed", "Closed: J8 r1, discussed", "Closed: J3 r1, superseded by J3 r2", "Left listed: J2 r1", "--replaced J2 r1"):
            self.assertIn(needed, said)
        self.assertNotRegex(said, "J9|J10")  # another subject, and a newer one
        self.assertEqual(self.unread(project), ["J10 r1", "J2 r1", "J9 r1"])
        self.assertNotIn(" read · ", self.log_of(project).read_text())
        lines, said = self.added(project, root, "J3 r2", "the lamps are fine", "--replaced", "J2 r1")  # as it said to
        self.assertEqual(lines, ["J2 r1 tell · history · superseded by J3 r2"])
        self.assertIn("Off the list already: J3 r2", said)
        self.assertEqual(self.unread(project), ["J10 r1", "J9 r1"])

    def test_the_worked_example_is_what_it_really_does(self):
        project = self.project("example")
        root = self.root(project, "example-root")
        before, day = (SRC / "examples" / "what-finished.md").read_text().split("## 6. The next day, with cards")
        steps = re.findall(r"`docs/runs/worker-log-([0-9-]+)\.md`:\n\n```text\n(.+?)```", before, re.S)
        logged, _printed, answered = re.findall(r"```text\n(.+?)```", day, re.S)
        self.log_of(project).unlink()  # the days of the example, and then today
        for when, lines in [*steps, ("2026-12-29", logged), ("2026-12-29", answered)]:
            with self.log_of(project).with_name(f"worker-log-{when}.md").open("a") as log:
                log.write(lines)
        self.log_of(project).touch()
        talk = day.split("## 7. ")[1]
        _coordinator, _discussed, *args = shlex.split(re.search(r"```sh\n(.+?)\n```", talk, re.S)[1])
        lines, said = self.added(project, root, *args)
        self.assertEqual(said.strip(), re.search(r"^> (.+)$", talk, re.M)[1])
        self.assertEqual(lines, [re.sub(r"\(the person, [^)]+\)", "(the person, NOW)", re.search(r"`(J8 r1 tell .+?)`", talk)[1])])
        self.assertEqual(self.unread(project), ["J12 r1"])

    def test_it_leaves_what_is_not_there_was_not_posted_or_still_asks_something(self):
        project = self.project("stays")
        root = self.root(project, "stays-root")
        self.told(project, "J3 r1", needs="D6, which track", tell="decide")
        self.told(project, "J4 r1", needs="P1, drive it in rain")
        self.told(project, "J5 r1", needs="which of the two", tell="decide")
        self.told(project, "J6 r1")
        self.told(project, "J7 r1", posted=False)
        self.told(project, "J8 r1")
        self.add(project, "D6 asked · Music · which track · from: J3 r1", "D7 asked · Nettle · how wide · from: J6 r1", 'D7 deferred · "later" (the person, 29 Dec 10:20) · back: 2099-01-04')
        for key, why in (("J3 r1", "D6"), ("J4 r1", "P1"), ("J5 r1", "which of the two"), ("J6 r1", "D7"), ("J7 r1", "never posted"), ("J44 r1", "no such result"), ("J3 r9", "no such result"), ("J7", "no such result")):
            lines, said = self.added(project, root, key, "yes, fine", code=1)
            self.assertEqual(lines, [], key)
            self.assertRegex(said, rf"Left listed: {key}\b.*{why}|Not closed: {key}\b.*{why}", key)
        lines, said = self.added(project, root, "J3 r1", "J8 r1", "yes, fine", "--replaced", "J7 r1", "J4 r1", code=1)  # one that stays does not hold up the others
        self.assertEqual([line.split(" tell")[0] for line in lines], ["J8 r1"])
        self.add(project, 'D6 decided · "the second" (the person, 29 Dec 10:15)', 'P1 tried · "it is fine" (the person, 29 Dec 10:16)', 'J5 r1 decision · "the left one" (the person, 29 Dec 10:17)')
        lines, said = self.added(project, root, "J3 r1", "J4 r1", "J5 r1", "yes, fine")
        self.assertEqual([line.split(" tell")[0] for line in lines], ["J3 r1", "J4 r1"])
        self.assertIn("Off the list already: J5 r1", said)

    def test_it_wants_words_and_results(self):
        project = self.project("words")
        root = self.root(project, "words-root")
        self.told(project, "J3 r1")
        for args in (["J3 r1"], ["J3", "r1"], ["J3 r1", ""], ["J3 r1", ' "" '], ["fine as it is"], ["J3 r1", "fine", "as", "it", "is"], ["D3", "fine"], ["J3 r1", "--replaced", "J2 r1"]):
            lines, said = self.added(project, root, *args, code=1)
            self.assertEqual(lines, [], args)
            self.assertIn("Nothing was written", said, args)
        self.assertEqual(self.unread(project), ["J3 r1"])

    def test_an_older_result_is_closed_only_by_a_newer_one_that_is_off_the_list(self):
        project = self.project("older")
        root = self.root(project, "older-root")
        for key, needs in (("J3 r1", "nothing"), ("J3 r2", "D6, which one"), ("J3 r3", "nothing")):
            self.told(project, key, needs=needs)
        for args in (["J3 r2", "fine", "--replaced", "J3 r1"], ["J3 r1", "fine", "--replaced", "J3 r3"]):
            lines, said = self.added(project, root, *args, code=1)
            self.assertNotIn("superseded", "".join(lines), args)
            self.assertIn(f"Left listed: {args[-1]}", said)
        self.assertEqual(self.unread(project), ["J3 r2", "J3 r3"])

    def test_nobody_but_the_root_can_say_it(self):
        project, root, coordinator = self.coordinated("only-root")
        self.told(project, "J3 r1")
        worker = self.dispatch(coordinator, "j3-lamps", "vehicle-artist", self.worktree(project, "j3-lamps"))["address"]
        second = self.root(project, "only-root-2")  # a terminal in the project that is not the root of its coordinator
        for who in (coordinator, worker, second, None):
            lines, said = self.added(project, who, "J3 r1", "fine as it is", code=1)
            self.assertEqual(lines, [], who)
            self.assertIn("only the root", said)
        by_hand = 'J3 r1 tell · history · discussed · "fine" (the person, 29 Dec 18:20)'
        done = self.tool(coordinator, "log", by_hand)
        self.assertEqual((done.returncode, "the root writes" in done.stderr), (1, True))
        self.assertEqual(self.tool(coordinator, "log", "J3 r1 tell · history · superseded by J8 r1").returncode, 0)  # its own to say, as before
        self.add(project, "J3 r1 tell · ready · there is a build of it now")  # news, and no question
        self.assertEqual(len(self.added(project, root, "J3 r1", "fine as it is")[0]), 1)
        self.add(project, "J3 r1 tell · decide · keep the band?")
        self.assertIn("keep the band?", self.added(project, root, "J3 r1", "fine as it is", code=1)[1])

    def test_it_is_quick_and_leaves_nothing_beside_the_skill(self):
        project = self.project("quick")
        root = self.root(project, "quick-root")
        for number in range(1, 400):
            self.told(project, f"J{number} r1", subject=f"Card {number}")
        began = time.monotonic()
        self.added(project, root, "J7 r1", "fine as it is")
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual(sorted(p.name for p in (self.box.data / "skills" / "guided-review").iterdir()), ["SKILL.md", "outstanding.py"])


class LostTest(CoordinatorCase):
    """hc tells nobody about a worker whose coordinator is gone. The next one hears of it all the same."""

    def test_the_next_coordinator_hears_from_the_workers_of_the_lost_one(self):
        project, root, first = self.coordinated("lost")
        name = self.got(first)["name"]
        lamps = self.dispatch(first, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        menu = self.dispatch(first, "j4-menu", "gameplay-engineer", self.worktree(project, "j4"), job="J4")["address"]
        self.hc("kill", first)
        self.until(lambda: any(f"{first} {name} exited" in m for m in self.inbox(root)), "the root hears that its coordinator is gone")
        self.hc("keys", lamps, "b")  # and now a worker stops on a question
        self.until(lambda: self.status(lamps) == "blocked", "blocked")
        self.assertIn(f"{lamps} j3-lamps (blocked)", self.tool(root, "status", cwd=project).stdout)

        done = self.tool(root, "start", cwd=project)
        self.assertEqual(done.returncode, 0, done.stderr)
        second = self.coordinators(project)[0]
        self.assertEqual((self.got(second)["name"], second == first), (name, False))
        self.until(lambda: self.inbox(second), "its first message")
        self.assertIn("Nothing new is authorised", self.inbox(second)[0])
        self.until(lambda: any(f"{lamps} j3-lamps is blocked (permission)" in m for m in self.inbox(second)), "what happened in between")
        self.by(menu, "send", name, "handoff: done. j4 at 1a2b3c4.")  # the worker was given the name, and the name has not changed
        self.until(lambda: any("handoff: done. j4" in m for m in self.inbox(second)), "a report to the name")
        self.refused(self.dispatch(second, "j3-lamps-again", "gameplay-engineer", self.worktree(project, "j3b")), "J3 already has a gameplay-engineer")

        self.hc("keys", lamps, "y")
        self.until(lambda: self.status(lamps) == "working", "answered")
        self.hc("keys", lamps, "b")  # a second question is news again
        self.until(lambda: sum("j3-lamps is blocked" in m for m in self.inbox(second)) == 2, "the second question")
        self.hc("kill", lamps)
        self.hc("kill", menu)
        self.until(lambda: any(f"{lamps} j3-lamps exited" in m for m in self.inbox(second)), "its end")
        self.until(lambda: self.got(f"{name}-watch")["state"] == "finished", "the watch ends when nobody is left to watch for")
        self.assertEqual(len(self.inbox(root)), 1, self.inbox(root))

    def test_what_happens_while_the_coordinator_is_blocked_reaches_it_afterwards(self):
        project, root, first = self.coordinated("held")
        old = self.dispatch(first, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.hc("kill", first)
        self.assertEqual(self.tool(root, "start", cwd=project).returncode, 0)
        second = self.coordinators(project)[0]
        self.until(lambda: self.inbox(second), "its first message")
        own = self.dispatch(second, "j4-menu", "gameplay-engineer", self.worktree(project, "j4"), job="J4")["address"]
        self.hc("keys", second, "b")
        self.until(lambda: self.status(second) == "blocked", "the coordinator has a question of its own")
        self.until(lambda: any(f"{second} {self.got(second)['name']} is blocked (permission)" in m for m in self.inbox(root)), "the root hears of it")
        report = self.by(own, "send", second, "handoff: done")
        self.assertEqual(report.returncode, 9)  # refused, and hc keeps nothing: the worker keeps it with `report` (test_mail.py)
        self.hc("keys", old, "b")
        self.hc("keys", own, "b")
        count = len(self.inbox(second))
        self.never(lambda: len(self.inbox(second)) > count, "something typed into its question")
        self.hc("keys", second, "y")
        for worker in (f"{old} j3-lamps", f"{own} j4-menu"):
            self.until(lambda: any(f"{worker} is blocked (permission)" in m for m in self.inbox(second)), f"{worker} afterwards")
        self.assertFalse(any("handoff: done" in m for m in self.inbox(second)))


class WatchTest(CoordinatorCase):
    """The watch is all that hears from the workers of a lost coordinator, so it does not stop at the first trouble."""

    def test_a_coordinator_that_looks_round_puts_a_lost_watch_back(self):
        project, root, coordinator = self.coordinated("rewatch")
        worker = self.dispatch(coordinator, "j3-rewatch", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.hc("kill", coordinator)
        self.assertEqual(self.tool(root, "start", cwd=project).returncode, 0)
        chief, watch = self.coordinators(project)[0], f"{self.got(self.coordinators(project)[0])['name']}-watch"
        self.hc("kill", watch)
        self.until(lambda: self.got(watch)["state"] == "finished", "the watch is gone")
        self.assertIn("nobody hears from it", self.tool(root, "status", cwd=project).stdout)  # whoever else asks starts nothing
        self.assertEqual(self.got(watch)["state"], "finished")
        self.assertIn("the watch passes on what happens to it", self.tool(chief, "status").stdout)
        self.assertEqual(self.got(watch)["state"], "live")
        self.hc("keys", worker, "b")
        self.until(lambda: any(f"{worker} j3-rewatch is blocked" in m for m in self.inbox(chief)), "the news, from the new watch")

    def test_it_goes_on_when_hc_does_not_answer_once(self):
        fake = self.box.root / "slow"
        fake.mkdir()
        (fake / "hc").write_text(f'#!/bin/sh\n[ -e {fake}/asked ] || {{ touch {fake}/asked; exit 1; }}\necho \'{{"result": {{"terminals": []}}}}\'\n')
        (fake / "hc").chmod(0o755)
        done = subprocess.run([self.script, "watch", "--project", str(self.box.work)], env=dict(self.box.env, PATH=f"{fake}:{self.box.env['PATH']}"),
                              capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("Nobody here is without a parent any more", done.stdout)


class NewRootTest(CoordinatorCase):
    """The root is replaced, and its coordinator and their workers go on."""

    def test_a_new_root_finds_the_coordinator_and_hears_when_it_stops(self):
        project, first, coordinator = self.coordinated("newroot")
        name = self.got(coordinator)["name"]
        second = self.root(project, "newroot-2")
        done = self.tool(second, "start", cwd=project)
        self.assertEqual(done.returncode, 1)  # two roots would each think that the coordinator asks them
        self.assertIn(f"{first} newroot-root", done.stderr)
        self.assertEqual(self.got(coordinator)["labels"]["root"], first)
        self.hc("kill", first)
        self.until(lambda: self.got(first)["state"] == "finished", "the first root is gone")
        self.assertEqual(self.got(coordinator)["state"], "live")
        done = self.tool(second, "start", cwd=project)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.coordinators(project), self.got(coordinator)["labels"]["root"]), ([coordinator], second))
        self.until(lambda: any(f"The root is now {second}" in m for m in self.inbox(coordinator)), "the coordinator is told")
        with self.log_of(project).open("a") as log:
            log.write("D5 asked · Nettle · how wide is the band? · from: J3\n")
        self.assertEqual(self.tool(coordinator, "to-root", "D5").returncode, 0)
        self.until(lambda: any("how wide is the band?" in m for m in self.inbox(second)), "the question")
        self.hc("keys", coordinator, "b")  # hc would tell only the root that is gone
        self.until(lambda: any(f"{coordinator} {name} is blocked (permission)" in m for m in self.inbox(second)), "the new root hears of it")
        self.hc("kill", coordinator)
        self.until(lambda: any(f"{coordinator} {name} exited" in m for m in self.inbox(second)), "and of its end")

    def test_a_root_takes_the_place_of_a_live_one_only_when_it_says_so(self):
        project, first, coordinator = self.coordinated("place")
        second = self.root(project, "place-2")
        self.assertEqual(self.tool(second, "start", "--take-over", cwd=project).returncode, 0)
        self.assertEqual(self.got(coordinator)["labels"]["root"], second)
        self.hc("keys", coordinator, "b")  # hc goes on telling the one that started it, which is no longer its root
        self.until(lambda: any(f"{coordinator} {self.got(coordinator)['name']} is blocked" in m for m in self.inbox(second)), "its root hears of it")

    def test_the_old_root_and_its_workers_write_to_the_coordinator_and_never_to_the_new_root(self):
        project = self.project("quiet")
        first, second = self.root(project, "quiet-root"), self.root(project, "quiet-2")
        self.addCleanup(self.close_all, project)
        old = self.dispatch(first, "j3-quiet", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.assertEqual(self.tool(first, "start", "Go.", cwd=project).returncode, 0)
        coordinator = self.coordinators(project)[0]
        name = self.got(coordinator)["name"]
        self.until(lambda: self.inbox(coordinator), "its first message")
        self.assertRegex(self.tool(coordinator, "status").stdout, rf"{old} j3-quiet .* {first} hears from it")  # it is the root still
        done = self.tool(second, "start", "--take-over", cwd=project)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.until(lambda: any(f"The root is now {second}, in place of {first}" in m for m in self.inbox(coordinator)), "the coordinator is told")
        told = next(m for m in self.inbox(coordinator) if "The root is now" in m)
        for needed in (f"{first}, if it is still live, and any workers it still has write to you, never to {second}", "Tell them so"):
            self.assertIn(needed, told)
        self.assertIn(f"{first} and any workers it still has write to {name}, not to you", done.stdout)
        self.assertNotIn("go on reporting to whoever started them", done.stdout)
        for shown in (done.stdout, self.tool(second, "status", cwd=project).stdout):
            self.assertRegex(shown, rf"{old} j3-quiet .* its reports go to the coordinator, and hc's notes to {first}, which started it")
        self.never(lambda: self.inbox(second) or self.inbox(first), "a message to a root that only the coordinator should get")

    def test_a_coordinator_that_could_not_be_told_of_its_new_root_is_told_later_in_the_same_words(self):
        project, first, coordinator = self.coordinated("untold")
        second = self.root(project, "untold-2")
        self.hc("keys", coordinator, "b")
        self.until(lambda: self.status(coordinator) == "blocked", "it has a question on its screen")
        done = self.tool(second, "start", "--take-over", cwd=project)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("It could not be told", done.stdout)
        later = next(line for line in done.stdout.splitlines() if "hc send" in line)
        for needed in (f"The root is now {second}, in place of {first}", f"write to you, never to {second}"):
            self.assertIn(needed, later)


class PutOffTest(CoordinatorCase):
    """What the person put off stays put off, whoever comes and goes, and comes back on its day."""

    def test_it_outlives_the_coordinator_the_root_the_day_and_the_next_install(self):
        project, root, first = self.coordinated("put-off")

        def day(ahead: int) -> str:
            return str(date.today() + timedelta(days=ahead))

        def listed(ahead: int) -> str:
            done = subprocess.run([sys.executable, "-I", "-B", str(self.box.data / "skills" / "guided-review" / "outstanding.py"),
                                   "--logs", str(self.log_of(project).parent), "--today", day(ahead)], capture_output=True, text=True, timeout=30)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            return done.stdout

        def stands(coordinator: str) -> None:
            self.assertRegex(listed(0), r'(?m)^LATER D5 \[Nettle\] how wide is the band\?.*"after the weekend" \(the person')
            self.assertIn("D5 deferred", self.tool(coordinator, "to-root", "D5").stderr)
            self.assertIn("J9 waits for D5", self.tool(coordinator, "log", release).stderr)
        release = "J8 released v1 · docs/a.md v1 at 7c6b5a4 · told J9"
        self.assertEqual(self.tool(first, "log", "D5 asked · Nettle · how wide is the band? · from: J3", "J9 waits for J8 · decision: D5, how wide the band is (the person) · "
                                   "source: docs/a.md · needs: it is built · released by: root · now: tools · held: the rest").returncode, 0)
        self.assertEqual(self.tool(first, "to-root", "D5").returncode, 0)
        self.assertEqual(self.tool(root, "log", f'D5 deferred · "after the weekend" (the person, 29 Dec 10:20) · back: {day(3)}', cwd=project).returncode, 0)
        stands(first)

        yesterday = self.log_of(project).with_name(f"worker-log-{day(-1)}.md")  # it is the next day now, and nobody is left
        self.log_of(project).rename(yesterday)
        before = yesterday.read_text()
        for gone in (first, root):
            self.hc("kill", gone)
            self.until(lambda: self.got(gone)["state"] == "finished", "gone")
        self.assertEqual(self.box.install("install", "--profile", str(JME)).returncode, 0)
        root = self.root(project, "put-off-2")
        self.assertEqual(self.tool(root, "start", cwd=project).returncode, 0)
        second = self.coordinators(project)[0]
        self.until(lambda: self.inbox(second), "its first message")
        stands(second)
        self.never(lambda: self.inbox(root), "a question that was put off, asked again")
        self.assertEqual(yesterday.read_text(), before)

        self.assertRegex(listed(3), r"(?m)^OPEN D5 \[Nettle\]")  # for the root's next review
        self.assertEqual(self.tool(root, "log", 'D5 decided · "keep it at 12" (the person, 1 Jan 09:10)', cwd=project).returncode, 0)
        self.assertNotIn("D5", listed(3))
        self.assertEqual(self.tool(second, "log", release).returncode, 0)


class FirstMessageTest(CoordinatorCase):
    def test_a_first_message_that_never_arrived_is_sent_once_by_the_same_command(self):
        project = self.project("trust")
        root = self.root(project, "trust-root")
        self.addCleanup(self.close_all, project)
        (project / "asks-first").touch()  # like the question whether it may trust the folder
        start = lambda: self.tool(root, "start", "Authorised: the lamps.", cwd=project)
        done = start()
        self.assertEqual(done.returncode, 1)
        self.assertIn("May I?", done.stderr)
        self.assertIn("run the same command again", done.stderr)
        coordinator = self.coordinators(project)[0]
        self.assertEqual(start().returncode, 1)  # the question is still open: nothing is typed over it
        self.hc("keys", coordinator, "y")
        self.until(lambda: self.status(coordinator) == "idle", "answered")
        self.assertEqual(self.inbox(coordinator), [])
        done = start()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.until(lambda: self.inbox(coordinator), "its first message")
        self.assertIn("already live", start().stdout)
        told = self.inbox(coordinator)[0]
        for needed in ("You are the coordinator of this project", "Three things go up to the root", "Authorised: the lamps.", f"Project: {project}"):
            self.assertIn(needed, told)
        self.never(lambda: len(self.inbox(coordinator)) > 1, "its first message twice")

    def test_another_launcher_for_the_coordinator_is_asked_for_by_name(self):
        project = self.project("other-model")
        root = self.root(project, "other-model-root")
        self.addCleanup(self.close_all, project)
        self.assertEqual(self.tool(root, "start", "--launcher", "sonnet-high", "Go.", cwd=project).returncode, 0)
        coordinator = self.coordinators(project)[0]
        self.assertEqual(self.got(coordinator)["labels"]["launcher"], "sonnet-high")
        self.assertIn("launcher sonnet-high, asked for by this terminal: claudejj --model sonnet --effort high", self.hc("read", coordinator).stdout)


class RefusedStartTest(CoordinatorCase):
    def test_a_coordinator_that_could_not_start_is_reported_with_the_reason(self):
        project = self.project("typo")
        root = self.root(project, "typo-root")
        done = self.tool(root, "start", "--launcher", "opus-hgih", "Go.", cwd=project)
        self.assertEqual(done.returncode, 1)
        self.assertIn("usual launcher was not used in its place", re.sub(r"\s+", " ", done.stderr))
        self.assertNotIn("run the same command again", done.stderr)  # there is no question to answer
        self.assertEqual(self.coordinators(project), [])

    def test_a_terminal_that_hc_does_not_list_is_not_started(self):
        fake = self.box.root / "fake"
        fake.mkdir()
        (fake / "hc").write_text('#!/bin/sh\necho \'{"result": {"terminals": []}}\'\n')
        (fake / "hc").chmod(0o755)
        done = subprocess.run([self.script, "check", "t9"], env=dict(self.box.env, PATH=f"{fake}:{self.box.env['PATH']}"),
                              capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (1, "hc does not list terminal t9\n"))


class ExampleTest(CoordinatorCase):
    """examples/coordinator.md, done for real from the first line to the last: every command, log line and message in it."""

    def test_the_worked_example_is_what_really_happens(self):
        text, project = (SRC / "examples" / "coordinator.md").read_text(), self.project("project")
        self.addCleanup(self.close_all, project)
        self.log_of(project).write_text("")
        root = self.root(project, "root")
        name = "coord-" + hashlib.sha256(str(project).encode()).hexdigest()[:6]
        pairs = [("/path/to/worktrees/", f"{self.box.work}/project-"), ("/path/to/project", str(project)), ("coord-1a2b3c", name),
                 ("worker-log-2026-12-29", f"worker-log-{date.today()}")]
        real = lambda words: functools.reduce(lambda said, pair: said.replace(*pair), pairs, words)
        shown = lambda words: functools.reduce(lambda said, pair: said.replace(*pair[::-1]), pairs, words)
        awk = re.search(r"```sh\n(awk .+?)```", (SRC / "agent.md").read_text(), re.S).group(1)
        chief = lambda: self.coordinators(project)[0]
        printed, heard = "", 0
        for language, block in re.findall(r"```(sh|text)\n(.+?)\n```", text, re.S):
            if language == "sh":
                who = chief() if " to-root " in block else root
                env = dict(self.box.env, HC_TERMINAL_ID=who, PATH=f"{self.box.data / 'bin'}:{self.box.env['PATH']}")
                done = subprocess.run(["sh", "-ec", real(block)], env=env, cwd=project, capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 0, f"{block}\n{done.stderr}")
                printed = shown(done.stdout)
                if " to-root J" in block or " to-root D" in block:
                    self.assertRegex(self.log_of(project).read_text().splitlines()[-1], r"^[JD]\d+ sent to root · t1 · \d+ [A-Z][a-z]{2} \d\d:\d\d$")
            elif block.startswith("<hc"):
                if " exited " in block:
                    self.hc("kill", chief())
                self.until(lambda: len(self.inbox(root)) > heard, block)
                self.assertEqual(shown(self.inbox(root)[heard]), block)
                heard += 1
            elif re.match(r"started: |t\d+ coord-", block):
                self.assertEqual(printed.strip(), block)
            elif block.startswith("PENDING "):
                self.assertEqual(shown(subprocess.run(["sh", "-c", awk], cwd=project, capture_output=True, text=True).stdout.strip()), block)
            else:
                for line in block.splitlines():
                    if start := re.match(r"(J\d+) dispatched · (\S+) \((t\d+)\) · (\S+) · /path/to/worktrees/(\S+) ", line):
                        job, worker, address, role, folder = start.groups()
                        self.assertEqual(self.dispatch(chief(), worker, role, self.worktree(project, folder), job=job)["address"], address)
                        self.until(lambda: self.inbox(address), "the brief")
                    elif line.startswith("J3 blocked "):
                        self.hc("keys", "t3", "b")
                        note = "<hc>t3 j3-nettle-lamps is blocked (permission). See: hc read t3</hc>"
                        self.assertIn(f"`{note}`", text)
                        self.until(lambda: note in self.inbox(chief()), note)
                    elif line.startswith("J3 resumed "):
                        self.hc("keys", "t3", "y")
                    elif line.startswith("J3 closed "):
                        self.hc("kill", "t3")
                        self.hc("rm", "t3")
                    who = root if re.match(r"\S+( r\d)? (reported|decided)", line) else chief()
                    done = self.tool(who, "log", real(line), cwd=project)
                    self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.tool(chief(), "to-root", "J3", "r1").returncode, 1)  # `ready` is not sent up
        self.by("t4", "send", name, "J4 handoff: no slower.")
        self.until(lambda: any("J4 handoff" in message for message in self.inbox(chief())), "the handoff, at the next coordinator")
        self.never(lambda: len(self.inbox(root)) > heard, "the root heard more than the example says")
        self.assertEqual((heard, "Four messages" in text), (4, True))


class FromBeforeTest(CoordinatorCase):
    """Workers that the root started before there was a coordinator. hc sets a terminal's parent once, when it starts."""

    def test_they_stay_with_the_root_and_nobody_does_their_job_twice(self):
        project = self.project("older")
        root = self.root(project, "older-root")
        self.addCleanup(self.close_all, project)
        folder = self.worktree(project, "j3")
        old = self.dispatch(root, "j3-lamps", "gameplay-engineer", folder)["address"]
        done = self.tool(root, "start", "Go.", cwd=project)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f"{old} j3-lamps", done.stdout)  # the root is told which ones go on reporting to it
        coordinator = self.coordinators(project)[0]
        self.until(lambda: self.inbox(coordinator), "its first message")
        for role, where, needed in (("gameplay-engineer", self.worktree(project, "j3b"), "J3 already has a gameplay-engineer"),
                                    ("test-reviewer", folder, "is already at work in")):
            self.refused(self.dispatch(coordinator, f"j3-{role[:4]}", role, where), needed, f"{old} j3-lamps")
        self.hc("keys", old, "b")
        self.until(lambda: any(f"{old} j3-lamps is blocked" in m for m in self.inbox(root)), "hc's note to the root")
        self.never(lambda: any("j3-lamps" in m for m in self.inbox(coordinator)[1:] if "exited" not in m), "a second one who hears of it")
        shown = self.tool(coordinator, "status").stdout
        self.assertIn(f"{old} j3-lamps (blocked)", shown)
        self.assertRegex(shown, rf"{old} j3-lamps .* {root} hears from it")
        self.assertEqual(json.loads(self.hc("ls", "--json").stdout)["terminals"][-1].get("name", ""), self.got(coordinator)["name"], "no watch: every parent is live")

    def test_status_without_a_coordinator_says_how_to_start_one(self):
        project = self.project("none")
        shown = self.tool(None, "status", cwd=project)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn(f"no coordinator is live for {project}", shown.stdout)
        self.assertIn(f"{self.script} start", shown.stdout)


# What hc says, with each terminal's start moved back by the hours that a test says have passed since. Nothing else is made up:
# the terminals, their labels and the messages are hc's own.
LATER = r"""#!%(python)s
import json, os, subprocess, sys
REAL, PASSED = %(real)r, %(passed)r
if sys.argv[1:2] == ["label"] and os.path.exists(PASSED + ".no-labels"):
    sys.exit("no label can be written")
if sys.argv[1:] != ["connect"]:
    os.execv(REAL, [REAL, *sys.argv[1:]])
done = subprocess.run([REAL, "connect"], input=sys.stdin.read(), capture_output=True, text=True)
said = json.loads(done.stdout.splitlines()[0])
passed = json.load(open(PASSED)) if os.path.exists(PASSED) else {}
for terminal in said["result"]["terminals"]:
    terminal["created_ms"] -= int(passed.get(terminal["address"], 0) * 3600000)
print(json.dumps(said))
"""


# The clock asks the socket itself. Give its copy the same time and unwritable labels as the hc shim above.
CLOCK_LATER = """
os.environ.setdefault("HC_TERMINAL_SOCKET", %(socket)r)
real_ask = ask_server

def ask_server(method, **params):
    passed = Path(%(passed)r)
    if method == "terminal.label" and Path(str(passed) + ".no-labels").exists():
        raise Refused("no label can be written")
    answer = real_ask(method, **params)
    if method == "terminal.list" and passed.exists():
        hours = json.loads(passed.read_text())
        for terminal in answer["terminals"]:
            terminal["created_ms"] -= int(hours.get(terminal["address"], 0) * 3600000)
    return answer


"""


class FourHoursTest(CoordinatorCase):
    """A job that has run four hours is looked at, and again four hours after each look. A program says so, and it only says so."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.passed = cls.box.root / "passed.json"
        shim = cls.box.shims / "hc"  # first on the PATH of every test, terminal and program here
        shim.write_text(LATER % {"python": sys.executable, "real": shutil.which("hc"), "passed": str(cls.passed)})
        shim.chmod(0o755)
        helper = Path(cls.script)  # this box's own copy asks every second, so that no test waits half a minute
        code = helper.read_text()
        assert code.count("\nTICK = 30 ") == 1
        sock = Path(cls.run_dir) / "herdr-core" / (cls.box.env["HC_SESSION"] + ".sock")
        fixture = CLOCK_LATER % {"socket": str(sock), "passed": str(cls.passed)}
        code = code.replace("def tell_due(", fixture + "def tell_due(")
        helper.write_text(code.replace("\nTICK = 30 ", "\nTICK = 1 "))

    def setUp(self):
        self.passed.unlink(missing_ok=True)

    def later(self, hours: float, *addresses: str) -> None:
        """For these terminals the clock stands that much further on: they are older, and so is what is written on them."""
        for address in addresses:
            for name in ("looked", "told"):
                if when := self.got(address)["labels"].get(name):
                    self.hc("label", address, f"{name}={int(when) - int(hours * 3600000)}")
        passed = json.loads(self.passed.read_text()) if self.passed.exists() else {}
        passed.update({address: passed.get(address, 0) + hours for address in addresses})
        new = self.passed.with_suffix(".new")
        new.write_text(json.dumps(passed))
        os.replace(new, self.passed)

    def job(self, name: str) -> tuple[Path, str, str, str]:
        """A project, its root, its coordinator and one worker on J3."""
        project, root, coordinator = self.coordinated(name)
        worker = self.dispatch(coordinator, f"j3-{name}", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.clock_runs(project)
        return project, root, coordinator, worker

    def told(self, coordinator: str) -> list[str]:
        return [message for message in self.inbox(coordinator) if " has run " in message]

    def hears(self, coordinator: str, times: int = 1) -> str:
        self.until(lambda: len(self.told(coordinator)) >= times, f"the message about four hours, number {times}")
        return self.told(coordinator)[times - 1]

    def stays_at(self, coordinator: str, times: int) -> None:
        time.sleep(5)  # here the clock asks every second
        self.assertEqual(len(self.told(coordinator)), times, self.inbox(coordinator))

    def clocks(self, project: Path) -> list[int]:
        pattern = f" -I -B {re.escape(self.script)} clock --project {re.escape(str(project))}$"
        return [int(pid) for pid in subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True).stdout.split()]

    def clock_runs(self, project: Path) -> None:
        self.until(lambda: len(self.clocks(project)) == 1, "one clock for the project")

    def lose_clock(self, project: Path) -> None:
        self.clock_runs(project)
        os.kill(self.clocks(project)[0], 15)  # this test box's own
        self.until(lambda: not self.clocks(project), "the clock is gone")

    def shown(self, coordinator: str, address: str) -> str:
        done = self.tool(coordinator, "status")
        self.assertEqual(done.returncode, 0, done.stderr)
        return next(line for line in done.stdout.splitlines() if line.startswith(f"  {address} "))

    def clock_module(self):
        loader = importlib.machinery.SourceFileLoader("coordinator_clock", str(SRC / "bin" / "coordinator"))
        helper = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        self.addCleanup(setattr, sys, "dont_write_bytecode", sys.dont_write_bytecode)
        sys.dont_write_bytecode = True
        loader.exec_module(helper)
        return helper

    def test_a_clock_without_a_socket_never_runs_hc_or_takes_silence_for_no_jobs(self):
        helper = self.clock_module()
        slept = []
        helper.time = types.SimpleNamespace(sleep=slept.append, time_ns=time.time_ns)
        with mock.patch.dict(os.environ, clear=True), mock.patch.object(subprocess, "run") as command:
            command.return_value.stdout = '{"result":{"terminals":[]}}'
            self.assertEqual(helper.clock(argparse.Namespace(project=str(self.box.root))), 0)
            command.assert_not_called()
        self.assertEqual(slept, [30] * 10)

    def test_the_clock_asks_hc_every_thirty_seconds(self):
        """The figure as it is installed. Everywhere else in these tests it is shortened."""
        helper = self.clock_module()
        slept, jobs_left = [], iter([True, True, False])
        helper.time = types.SimpleNamespace(sleep=slept.append)
        helper.ask_server = lambda *a, **kw: {"terminals": [{"address": "t1", "state": "live", "pid": os.getpid()}]}
        helper.tell_due = lambda *_: next(jobs_left)
        with mock.patch.dict(os.environ):
            self.assertEqual(helper.clock(argparse.Namespace(project=str(self.box.work))), 0)
        self.assertEqual(slept, [30, 30])

    def test_the_coordinator_is_told_at_four_hours_and_not_before(self):
        project, root, coordinator, worker = self.job("told")
        self.later(3.9, worker)
        self.stays_at(coordinator, 0)
        self.assertRegex(self.shown(coordinator, worker), r" J3 · 3\.9 h · ")
        self.assertNotIn("due", self.shown(coordinator, worker))
        self.later(0.1, worker)
        said = self.hears(coordinator)
        for needed in ("J3 has run 4.0 hours", f"{worker} j3-told", "gameplay-engineer on opus-high", "split it",
                       "move the rest to a lighter model", "let it go on", f'{self.script} look J3 "goes on" '):
            self.assertIn(needed, said)
        self.assertRegex(self.shown(coordinator, worker), r" J3 · 4\.0 h, J3 is due a look · ")
        self.assertEqual(self.got(worker)["state"], "live")  # it tells, and does nothing else
        self.never(lambda: self.inbox(root) or len(self.inbox(worker)) > 1, "somebody else was told")

    def test_it_says_so_once_and_again_after_four_more_hours_without_a_look(self):
        project, _root, coordinator, worker = self.job("once")
        self.later(4, worker)
        self.hears(coordinator)
        self.stays_at(coordinator, 1)
        self.lose_clock(project)
        self.assertEqual(self.tool(coordinator, "status").returncode, 0)
        self.clock_runs(project)
        self.stays_at(coordinator, 1)  # the new one knows that it was said
        self.later(3.9, worker)
        self.stays_at(coordinator, 1)
        self.later(0.1, worker)
        self.assertIn("J3 has run 8.0 hours", self.hears(coordinator, 2))

    def test_the_next_message_comes_four_hours_after_the_look_and_not_after_the_last_message(self):
        project, _root, coordinator, worker = self.job("looked")
        self.later(10, worker)
        self.hears(coordinator)
        self.later(2, worker)  # it looks two hours after it was told
        done = self.tool(coordinator, "look", "J3", "goes on", "the last pictures are running, done within the hour")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.log_of(project).read_text().splitlines()[-1],
                         "J3 four hours · goes on: the last pictures are running, done within the hour")
        self.assertNotIn("due", self.shown(coordinator, worker))
        self.later(3.9, worker)  # almost six hours since the message
        self.stays_at(coordinator, 1)
        self.later(0.1, worker)
        self.hears(coordinator, 2)

    def test_a_look_is_remembered_by_a_new_coordinator(self):
        project, root, first, worker = self.job("remembered")
        self.later(10, worker)
        self.hears(first)
        self.assertEqual(self.tool(first, "look", "J3", "goes on", "it waits for the render queue").returncode, 0)
        self.hc("kill", first)
        self.until(lambda: self.got(first)["state"] == "finished", "the first one is gone")
        self.assertEqual(self.tool(root, "start", cwd=project).returncode, 0)
        second = self.coordinators(project)[0]
        self.until(lambda: self.inbox(second), "its first message")
        self.clock_runs(project)
        self.stays_at(second, 0)
        self.assertNotIn("due", self.shown(second, worker))
        self.later(4, worker)
        self.assertIn(f"{worker} j3-remembered", self.hears(second))

    def test_a_lost_clock_is_put_back_by_what_the_coordinator_runs_anyway(self):
        project, _root, coordinator, worker = self.job("lost-clock")
        for command in (["status"], ["log", "J3 subject · Nettle"], ["wait", "--timeout", "1"]):
            self.lose_clock(project)
            done = self.tool(coordinator, *command)
            self.assertEqual(done.returncode, 0, f"{command}: {done.stderr}")
            self.clock_runs(project)
        for _ in range(3):
            self.assertEqual(self.tool(coordinator, "status").returncode, 0)
        time.sleep(1)
        self.assertEqual(len(self.clocks(project)), 1, "one is enough")
        self.lose_clock(project)
        self.later(4, worker)
        self.stays_at(coordinator, 0)  # nothing runs that could say it
        done = self.tool(coordinator, "wait", "--timeout", "8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('"reason"', done.stdout)  # it is hc's wait, and says what hc's says
        self.hears(coordinator)

    def test_the_clock_ends_with_the_last_worker_and_never_starts_hc_again(self):
        project, _root, coordinator, worker = self.job("ends")
        self.hc("kill", worker)
        self.until(lambda: not self.clocks(project), "no worker, no clock")
        self.dispatch(coordinator, "j4-ends", "gameplay-engineer", self.worktree(project, "j4"), job="J4")
        self.clock_runs(project)
        self.hc("server", "stop")
        self.until(lambda: not self.clocks(project), "the clock ended with hc")
        sockets = list(Path(self.run_dir).rglob("*.sock"))
        time.sleep(3)
        self.assertFalse([s for s in sockets if subprocess.run(["lsof", "-t", str(s)], capture_output=True, text=True).stdout], "hc was started again")

    def test_neither_the_coordinator_nor_a_blind_reviewer_is_a_job(self):
        project, _root, coordinator = self.coordinated("no-job")
        folder = self.box.work / "no-job-look"
        folder.mkdir()
        (folder / "picture-1.png").write_bytes(PNG)
        blind = self.dispatch(coordinator, "j9-look", "visual-reviewer", folder, job="J9", task=f"Image: {folder}/picture-1.png. What do you see?")["address"]
        self.later(10, coordinator, blind)
        self.assertNotIn("due", self.tool(coordinator, "status").stdout)
        self.stays_at(coordinator, 0)
        self.assertEqual(self.clocks(project), [])
        worker = self.dispatch(coordinator, "j3-no-job", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.later(10, worker)
        said = self.hears(coordinator)
        for unwanted in ("J9", f"{blind} ", "visual-reviewer", "coord-"):
            self.assertNotIn(unwanted, said.split(". Look at it")[0])
        self.stays_at(coordinator, 1)
        self.assertNotIn("due", self.shown(coordinator, blind))
        self.assertEqual((self.got(blind)["state"], self.got(blind)["labels"]), ("live", {"job": "J9"}))  # a label would end it
        done = self.tool(coordinator, "look", "J9", "goes on", "it has not answered")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no job J9", done.stderr)

    def test_what_the_root_started_stays_the_roots_until_another_is_root(self):
        project = self.project("roots-own")
        root = self.root(project, "roots-own-root")
        self.addCleanup(self.close_all, project)
        old = self.dispatch(root, "j3-old", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.assertEqual(self.tool(root, "start", "Go.", cwd=project).returncode, 0)
        coordinator = self.coordinators(project)[0]
        self.until(lambda: self.inbox(coordinator), "its first message")
        self.later(10, old)
        self.assertRegex(self.shown(coordinator, old), r" J3 · 10\.0 h · ")
        self.assertNotIn("due", self.shown(coordinator, old))
        self.stays_at(coordinator, 0)
        self.assertEqual(self.tool(self.root(project, "roots-own-2"), "start", "--take-over", cwd=project).returncode, 0)
        self.assertIn("due", self.shown(coordinator, old))  # the old root and its workers write to the coordinator now
        self.assertIn(f"{old} j3-old", self.hears(coordinator))

    def test_a_job_that_waits_counts_and_its_workers_are_named_together(self):
        project, _root, coordinator, worker = self.job("waits")
        review = self.dispatch(coordinator, "j3-review", "test-reviewer", self.worktree(project, "j3-review"), "--label", "launcher=sonnet-high")["address"]
        self.hc("keys", worker, "b")  # it waits for a person
        self.until(lambda: self.status(worker) == "blocked", "blocked")
        self.later(10, worker)
        said = self.hears(coordinator)
        for needed in ("J3 has run 10.0 hours", f"{worker} j3-waits (gameplay-engineer on opus-high)", f"{review} j3-review (test-reviewer on sonnet-high)"):
            self.assertIn(needed, said)
        self.stays_at(coordinator, 1)  # one job, one message
        self.assertRegex(self.shown(coordinator, review), r" J3 · 0\.0 h, J3 is due a look · ")

    def test_what_a_busy_coordinator_cannot_be_given_is_given_afterwards_and_once(self):
        _project, _root, coordinator, worker = self.job("busy-chief")
        self.hc("keys", coordinator, "b")
        self.until(lambda: self.status(coordinator) == "blocked", "it has a question on its screen")
        self.later(4, worker)
        time.sleep(5)
        self.assertNotIn("told", self.got(worker)["labels"])
        self.assertEqual(self.told(coordinator), [])
        self.hc("keys", coordinator, "y")
        self.hears(coordinator)
        self.stays_at(coordinator, 1)

    def test_a_message_that_cannot_be_noted_is_not_said_over_and_over(self):
        _project, _root, coordinator, worker = self.job("unnoted")
        flag = Path(f"{self.passed}.no-labels")
        flag.touch()
        self.addCleanup(flag.unlink, missing_ok=True)
        self.later(4, worker)
        self.hears(coordinator)
        self.stays_at(coordinator, 1)

    def test_a_look_wants_a_reason_one_of_three_words_and_a_job_that_is_there(self):
        project, root, coordinator, worker = self.job("reason")
        self.later(10, worker)
        self.hears(coordinator)
        before = self.log_of(project).read_text()
        for args in (["J3", "goes on", ""], ["J3", "split", " \n "], ["J3", "lighter"]):
            done = self.tool(coordinator, "look", *args)
            self.assertEqual(done.returncode, 1, args)
            self.assertIn("one line why", done.stderr, args)
        self.assertEqual(self.tool(coordinator, "look", "J3", "wait", "no such word").returncode, 2)
        self.assertIn("no job J7", self.tool(coordinator, "look", "J7", "split", "a typo").stderr)
        for who in (root, worker):
            self.assertIn("only the coordinator", self.tool(who, "look", "J3", "split", "not mine to say").stderr)
        self.assertEqual(self.log_of(project).read_text(), before)
        self.assertNotIn("looked", self.got(worker)["labels"])
        self.assertIn("due", self.shown(coordinator, worker))
        for choice, why in (("split", "the trees are J12"), ("lighter", "what is left is\nrepeating it"), ("goes on", "done within the hour")):
            self.assertEqual(self.tool(coordinator, "look", "J3", choice, why).returncode, 0)
        self.assertEqual(self.log_of(project).read_text(), before + "J3 four hours · split: the trees are J12\n"
                         "J3 four hours · lighter: what is left is repeating it\nJ3 four hours · goes on: done within the hour\n")


if __name__ == "__main__":
    unittest.main()
