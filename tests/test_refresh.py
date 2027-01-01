"""Tests for a coordinator that weighs its own conversation and starts afresh in the same terminal. Stdlib only, offline.

As in test_coordinator.py: the installed `bin/coordinator`, the real hc in a private session, and stand-in agents, whose
turn ends when the test presses `d`. The session records are made up here, in the throwaway home, in the form Claude Code
writes them: one JSON object a line, and a step's tokens under `message.usage`.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hivemind import JME, SRC, Base  # noqa: E402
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
        asked = f"Coordinator refresh asked · {name} · 212k tokens a step · half done: J3's handoff is read, its blind review is not started\n"
        self.assertEqual(self.log_of(project).read_text(), before + asked)  # its note is safe first, and nothing is claimed before it is done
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
        self.until(lambda: self.log_of(project).read_text() != before + asked, "the log's line")
        self.assertEqual(self.log_of(project).read_text(), before + asked + f"Coordinator refreshed · {name} · 212k tokens a step · half done: "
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

    # --- never in the middle of a job, and nothing forgotten

    def heavy(self, name: str) -> tuple[Path, str, str, int]:
        project, root, coordinator = self.coordinated(name)
        self.record(project, self.got(coordinator)["name"], 250_000)
        return project, root, coordinator, len(self.inbox(coordinator))

    def asked(self, coordinator: str, *words: str) -> None:
        done = self.tool(coordinator, "refresh", *words)
        self.assertEqual(done.returncode, 0, done.stderr)

    def not_emptied(self, coordinator: str, why: str) -> None:
        self.until(lambda: any("Your conversation was not emptied" in m for m in self.inbox(coordinator)), "word that it was not emptied")
        self.assertIn(why, next(m for m in self.inbox(coordinator) if "Your conversation was not emptied" in m))
        self.assertNotIn("/clear", self.inbox(coordinator))
        self.assertEqual(self.got(coordinator)["labels"]["fresh"], "lapsed")

    def refused(self, coordinator: str, needed: str, *words: str) -> None:
        done = self.tool(coordinator, "refresh", *words)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn(needed, done.stderr)
        self.assertNotIn("fresh", self.got(coordinator)["labels"])

    def test_it_is_refused_while_a_job_is_half_dispatched_or_stands_still_and_the_note_does_not_say_so(self):
        project, root, coordinator, _ = self.heavy("half")
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        before = self.log_of(project).read_text()
        self.refused(coordinator, "the log has no `dispatched` line", "nothing half done")
        self.assertEqual(self.log_of(project).read_text(), before)
        self.assertEqual(self.tool(coordinator, "log", "J3 dispatched · j3-lamps · gameplay-engineer").returncode, 0)
        self.turn_ends(worker)  # it asked something, or handed off: nobody has written down which
        self.refused(coordinator, "J3: ", "nothing half done")
        self.hc("kill", worker)
        done = self.tool(coordinator, "job", "open", "J4", "--role", "gameplay-engineer", "--name", "j4-lamps", "--worktree", str(self.worktree(project, "j4")),
                         "--branch", "j4", "--base", "1a2b3c4", "--scope", "a/")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.refused(coordinator, "J4: open in the job store, and j4-lamps is not live", "J3 is closed")
        self.asked(coordinator, "J4 is not started yet")

    def test_it_is_refused_while_a_report_waits_in_its_letter_box(self):
        project, root, coordinator, _ = self.heavy("post")
        letter = self.box.root / "state" / "hivemind" / "mail" / self.got(coordinator)["name"] / "new" / "1-t9.json"
        letter.parent.mkdir(parents=True)
        letter.write_text("{}")
        self.refused(coordinator, "there are reports in your letter box", "nothing half done")

    def test_a_log_that_cannot_take_the_note_empties_nothing(self):
        project, root, coordinator, _ = self.heavy("nolog")
        log = self.log_of(project)
        log.chmod(0o400)
        self.addCleanup(log.chmod, 0o600)
        self.refused(coordinator, "ermission denied", "nothing half done")

    def test_a_turn_that_ran_since_it_was_asked_keeps_the_conversation(self):
        project, root, coordinator, got = self.heavy("again")
        self.asked(coordinator, "nothing half done")
        stop = next(line.split()[0] for line in subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout.splitlines()
                    if f"refreshing {coordinator} " in line and str(project) in line)
        os.kill(int(stop), signal.SIGSTOP)  # a busy computer: the helper comes to look only later
        self.turn_ends(coordinator)
        self.assertEqual(self.by(root, "send", coordinator, "one more thing").returncode, 0)
        self.until(lambda: self.status(coordinator) == "working", "a turn about that")
        self.turn_ends(coordinator)
        os.kill(int(stop), signal.SIGCONT)
        self.not_emptied(coordinator, "another turn has run")

    def test_a_message_within_the_last_turn_keeps_the_conversation(self):
        project, root, coordinator, got = self.heavy("within")
        self.asked(coordinator, "nothing half done")
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        line = json.dumps({"type": "user", "timestamp": now, "message": {"role": "user", "content": '<hc from="t9 j9-doors">which of the two?</hc>'}})
        self.record(project, self.got(coordinator)["name"], 250_000, after=line + "\n")
        self.turn_ends(coordinator)
        self.not_emptied(coordinator, "1 message(s) came in after you asked for it")

    def test_a_worker_that_stops_meanwhile_keeps_the_conversation(self):
        project, root, coordinator, got = self.heavy("stops")
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.assertEqual(self.tool(coordinator, "log", "J3 dispatched · j3-lamps · gameplay-engineer").returncode, 0)
        self.asked(coordinator, "nothing half done")
        self.turn_ends(worker)
        self.turn_ends(coordinator)
        self.not_emptied(coordinator, "J3: ")

    def test_asked_twice_it_is_emptied_once(self):
        project, root, coordinator, got = self.heavy("double")
        self.asked(coordinator, "the first note")
        self.asked(coordinator, "the second note")
        self.turn_ends(coordinator)
        self.until(lambda: "/clear" in self.inbox(coordinator), "what empties it")
        self.turn_ends(coordinator)
        self.until(lambda: len(self.inbox(coordinator)) == got + 2, "its role again")
        self.assertIn("the second note", self.inbox(coordinator)[-1])
        self.never(lambda: self.inbox(coordinator).count("/clear") > 1, "a second emptying")

    def test_a_message_in_the_very_moment_of_emptying_is_given_back(self):
        project, root, coordinator, got = self.heavy("moment")
        self.asked(coordinator, "nothing half done")
        self.turn_ends(coordinator)
        self.until(lambda: self.inbox(coordinator)[-1] == "/clear", "what empties it")
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        line = json.dumps({"type": "user", "timestamp": now, "message": {"role": "user", "content": '<hc from="t9 j9-doors">handoff: done</hc>'}})
        self.record(project, self.got(coordinator)["name"], 250_000, after=line + "\n")
        self.turn_ends(coordinator)
        self.until(lambda: len(self.inbox(coordinator)) == got + 2, "its role again")
        self.assertIn('your note does not know them:\n<hc from="t9 j9-doors">handoff: done</hc>', self.inbox(coordinator)[-1])

    def test_a_program_that_empties_itself_without_a_turn_gets_its_role_too(self):
        hm = coordinator_module()
        live = {"state": "live", "turn": 4, "status": {"state": "idle"}, "status_ms": 20}
        with mock.patch.object(hm, "terminals", return_value={"t1": live}):
            self.assertEqual(hm.quiet("t1", 5, 3, was=10), live)  # it changed since, and hc counted no turn
            self.assertIsNone(hm.quiet("t1", 5, 2))


def coordinator_module():
    loader = importlib.machinery.SourceFileLoader("hm_coordinator", str(SRC / "bin" / "coordinator"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("hm_coordinator", loader))
    loader.exec_module(module)
    return module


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
