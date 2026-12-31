"""Tests for a coordinator that weighs its own conversation and starts afresh in the same terminal. Stdlib only, offline.

As in test_coordinator.py: the installed `bin/coordinator`, the real hc in a private session, and stand-in agents, whose
turn ends when the test presses `d`. The session records are made up here, in the throwaway home, in the form Claude Code
writes them: one JSON object a line, and a step's tokens under `message.usage`.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hivemind import JME, Base  # noqa: E402
from test_coordinator import CoordinatorCase  # noqa: E402


class WeightCase(CoordinatorCase):
    def record(self, project: Path, name: str, tokens: int | None, mine: bool = True, file: str = "s1", after: str = "") -> Path:
        """A session record in the project's folder of the account's store, with one step of that many tokens."""
        folder = self.box.home / ".claude-jj" / "projects" / re.sub("[^A-Za-z0-9]", "-", os.path.realpath(project))
        folder.mkdir(parents=True, exist_ok=True)
        first = f"Project: {project}. You are {name}. The root is t1. Run log: x." if mine else "You are the root for this project."
        lines = [json.dumps({"type": "user", "message": {"role": "user", "content": first}})]
        if tokens is not None:
            usage = {"input_tokens": 10, "cache_read_input_tokens": tokens - 1010, "cache_creation_input_tokens": 1000, "output_tokens": 77}
            lines += [json.dumps({"type": "assistant", "message": {"id": "m0", "usage": {"input_tokens": 5}}}),
                      json.dumps({"type": "assistant", "isSidechain": True, "message": {"id": "side", "usage": {"input_tokens": 999_999}}}),
                      json.dumps({"type": "assistant", "message": {"id": "m1", "usage": usage}})]
        path = folder / f"{file}.jsonl"
        path.write_text("\n".join(lines) + "\n" + after)
        return path

    def turn_ends(self, terminal: str) -> None:
        self.hc("keys", terminal, "d")
        self.until(lambda: self.status(terminal) == "done", "its turn ends")


class WeightTest(WeightCase):
    def test_the_weight_is_the_tokens_of_the_last_step_of_its_own_record(self):
        project, root, coordinator = self.coordinated("scale")
        name, helper = self.got(coordinator)["name"], self.script
        self.assertIn("unknown: no session record", self.tool(coordinator, "weight").stdout)
        self.record(project, name, None)
        self.assertIn("has no step with its tokens yet", self.tool(coordinator, "weight").stdout)
        self.record(project, name, 150_000)
        self.assertEqual(self.tool(coordinator, "weight").stdout.strip(), "150k tokens are read at each step of this conversation. Below 200k: carry on.")
        big = json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "content": "x" * 3_000_000}]}}) + "\n"
        self.record(project, name, 212_345, after=big)  # a picture or a long file after the last step: still found, from the end
        said = self.tool(coordinator, "weight").stdout.strip()
        self.assertEqual(said, f'212k tokens are read at each step of this conversation. From 200k you start afresh: {helper} refresh "<what is half done>"')
        newer = self.record(project, name, 900_000, mine=False, file="root")  # the root's record is in the same folder, and is not weighed
        os.utime(newer, (newer.stat().st_atime, newer.stat().st_mtime + 60))
        self.assertIn("212k tokens", self.tool(coordinator, "weight").stdout)
        for other in (root, None):
            refused = self.tool(other, "weight")
            self.assertEqual(refused.returncode, 1)
            self.assertIn("only a coordinator's terminal is weighed", refused.stderr)

    def test_a_heavy_coordinator_is_told_at_its_wait_once_in_a_while_and_a_light_one_never(self):
        project, root, coordinator = self.coordinated("told")
        name = self.got(coordinator)["name"]
        self.record(project, name, 199_000)
        self.assertEqual(self.tool(coordinator, "wait", "--timeout", "1").stdout.count("refresh"), 0)
        self.record(project, name, 231_000)
        said = self.tool(coordinator, "wait", "--timeout", "30")  # it ends at once, with this
        self.assertEqual(said.returncode, 0, said.stderr)
        for needed in ("Your conversation is 231k tokens now", "From 200k you start afresh", "When no review or dispatch is half done",
                       f'{self.script} refresh "<what is half done, in a line or two, or: nothing half done>"', "Your workers, your name and your letter box stay"):
            self.assertIn(needed, said.stdout)
        again = self.tool(coordinator, "wait", "--timeout", "1")  # and not at every wait: it waits as before
        self.assertNotIn("Your conversation is", again.stdout)
        self.assertNotIn("Your conversation is", self.tool(root, "wait", "--timeout", "1").stdout)

    def test_a_profile_that_does_not_say_where_the_sessions_are_asks_nothing(self):
        project = self.project("mute")
        root = self.root(project, "mute-root")
        self.addCleanup(self.close_all, project)
        self.assertEqual(self.tool(root, "start", "--launcher", "astra-high", "Go.", cwd=project).returncode, 0)  # a wrapper without [fresh:…]
        coordinator = self.coordinators(project)[0]
        self.record(project, self.got(coordinator)["name"], 500_000)
        self.assertIn("unknown: the profile has no [fresh:codexjj]", self.tool(coordinator, "weight").stdout)
        self.assertNotIn("Your conversation is", self.tool(coordinator, "wait", "--timeout", "1").stdout)
        refused = self.tool(coordinator, "refresh", "nothing half done")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("ask the root to replace you", refused.stderr)


class RefreshTest(WeightCase):
    def test_it_is_emptied_when_its_turn_has_ended_and_gets_its_role_and_its_own_note_again(self):
        project, root, coordinator = self.coordinated("anew")
        name = self.got(coordinator)["name"]
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.record(project, name, 212_345)
        before, got = self.log_of(project).read_text(), len(self.inbox(coordinator))
        for words, needed in (((), "say what is half done"), ((" ",), "say what is half done")):
            self.assertIn(needed, self.tool(coordinator, "refresh", *words).stderr)
        self.assertIn("only a coordinator empties its own conversation", self.tool(root, "refresh", "nothing").stderr)
        done = self.tool(coordinator, "refresh", "J3's handoff is read,", "its blind review is not started")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("End your turn now, and run nothing more", done.stdout)
        self.never(lambda: len(self.inbox(coordinator)) > got, "something typed into a turn that still runs")
        self.assertEqual(self.log_of(project).read_text(), before)  # and nothing is claimed before it is done
        self.turn_ends(coordinator)
        self.until(lambda: self.inbox(coordinator)[-1] == "/clear", "what empties it")
        self.turn_ends(coordinator)
        self.until(lambda: len(self.inbox(coordinator)) == got + 2, "its role again")
        told = self.inbox(coordinator)[-1]
        for needed in ("You are the coordinator of this project", "Three things go up to the root", f"Project: {project}. You are {name}. The root is {root}.",
                       "Your conversation was emptied to keep it small", "Nothing new is authorised with this message", "Do not read the guide",
                       f"`{self.script} board`", f"`{self.script} inbox`", "from its last `Coordinator refreshed` line on",
                       "Your own note from before: J3's handoff is read, its blind review is not started"):
            self.assertIn(needed, told)
        self.until(lambda: self.got(coordinator)["labels"].get("fresh", "").isdigit(), "the label says that it is done")
        self.until(lambda: self.log_of(project).read_text() != before, "the log's line")
        self.assertEqual(self.log_of(project).read_text(), before + f"Coordinator refreshed · {name} · 212k tokens a step · half done: "
                         "J3's handoff is read, its blind review is not started\n")
        self.assertEqual((self.got(coordinator)["address"], self.got(coordinator)["name"], self.got(worker)["parent"]), (coordinator, name, coordinator))
        self.by(worker, "send", coordinator, "handoff: done")  # the same terminal, so the worker's report still lands
        self.until(lambda: any("handoff: done" in m for m in self.inbox(coordinator)), "the report")
        self.assertEqual(self.tool(root, "stats", "today").returncode, 0)  # the readers of the log take the new line
        self.assertEqual(self.tool(coordinator, "to-root", "J3").returncode, 1)  # and it asks nothing of the root

    def test_one_that_was_emptied_and_did_not_get_its_role_is_the_roots_to_repair(self):
        project, root, coordinator = self.coordinated("stuck")
        name = self.got(coordinator)["name"]
        self.record(project, name, 250_000)
        self.assertEqual(self.tool(coordinator, "refresh", "nothing half done").returncode, 0)
        self.turn_ends(coordinator)
        self.until(lambda: self.inbox(coordinator)[-1] == "/clear", "what empties it")
        self.hc("keys", coordinator, "b")  # and then a question on its screen, where nothing may be typed
        self.until(lambda: self.status(coordinator) == "blocked", "the question")
        for _ in range(900):
            if any("was to start afresh and has not got its role back" in m for m in self.inbox(root)):
                break
            self.never(lambda: False, "")
        said = next(m for m in self.inbox(root) if "was to start afresh" in m)
        self.assertIn(f"{coordinator} {name}", said)
        self.assertIn(f"Give it back: {self.script} start", said)
        self.assertEqual(self.got(coordinator)["labels"]["fresh"], "pending")
        self.assertNotIn("Coordinator refreshed", self.log_of(project).read_text())
        self.hc("keys", coordinator, "y")
        self.turn_ends(coordinator)
        got = len(self.inbox(coordinator))
        done = self.tool(root, "start", cwd=project)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("has its role and your text again", done.stdout)
        self.until(lambda: len(self.inbox(coordinator)) == got + 1, "its role")
        self.assertIn("You are the coordinator of this project", self.inbox(coordinator)[-1])
        self.assertTrue(self.got(coordinator)["labels"]["fresh"].isdigit())
        self.assertIn("already live", self.tool(root, "start", cwd=project).stdout)  # and not a second time


class ProfileTest(Base):
    def test_the_profile_says_for_each_account_where_its_sessions_are_and_what_empties_one(self):
        self.installed()
        text = (self.box.data / "profile.conf").read_text()
        for needed in ("[fresh:claudejj]", "sessions = ~/.claude-jj", "clear = /clear", "at = 200000"):
            self.assertIn(needed, text)
        for change, needed in ((lambda t: t.replace("[fresh:claudejj]", "[fresh:nobody]"), "[fresh:nobody]: no launcher has the wrapper 'nobody'"),
                               (lambda t: t.replace("clear = /clear\n", ""), "needs clear = "), (lambda t: t.replace("sessions = ~/.claude-jj\n", ""), "needs clear = "),
                               (lambda t: t.replace("at = 200000", "at = 50000"), "at is a number of tokens, 100000 or more"),
                               (lambda t: t.replace("at = 200000", "at = lots"), "at is a number of tokens")):
            profile = self.box.root / "changed.conf"
            profile.write_text(change(JME.read_text()))
            done = self.box.install("install", "--profile", str(profile))
            self.assertEqual(done.returncode, 1, needed)
            self.assertIn(needed, done.stderr)

    def test_the_pages_say_when_a_coordinator_starts_afresh_and_what_it_reads_then(self):
        self.installed()
        role = (self.box.templates / "coordinator.md").read_text()
        helper = str(self.box.data / "bin" / "coordinator")
        for needed in (f"{helper} refresh", "Every step reads the whole conversation again"):
            self.assertIn(needed, role)
        from test_hivemind import SRC
        for page, needed in (("agent.md", ("A coordinator that has grown heavy starts afresh", "`[fresh:<wrapper>]`", "`coordinator weight`", "`coordinator refresh \"<what is half done>\"`",
                                            "The root's own conversation grows in the same way")),
                             ("skills/coordinate/SKILL.md", ("`coordinator wait` says that your conversation has grown heavy", "coordinator refresh"))):
            for words in needed:
                self.assertIn(words, (SRC / page).read_text(), page)


if __name__ == "__main__":
    unittest.main()
