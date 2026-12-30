"""Made-up records only. No real account, agent, terminal or network."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
import hm_sessions as sessions
import hm_stats as stats

DAY = date(2025, 2, 4)
NOW = datetime(2025, 2, 4, 12, 15)
MSG = '<hc from="t1 coord-bbb222">D9 asked · sample</hc>'


def write(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(x) + "\n" for x in records))
    return path


class StatsTest(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.home = Path(box.name).resolve()
        self.root = self.home / "personal" / "postcards"
        (self.root / ".git").mkdir(parents=True)
        self.cache = self.home / "tmp"
        self.cache.mkdir()
        patch = mock.patch("tempfile.gettempdir", return_value=str(self.cache))
        patch.start()
        self.addCleanup(patch.stop)

    def log(self, *lines, day=DAY):
        (self.root / f"worker-log-{day}.md").write_text("\n".join(lines))

    def project(self):
        p = stats.Project(self.root, self.root, "bbb222", ["maker"], ["small"])
        p.complete(self.home)
        return p

    def test_one_job_per_number_and_one_result_per_round(self):
        self.log("J1 dispatched · one (t1) · maker · launcher small",
                 "J1 dispatched · again (t2)", "J1 r1 result · stage: partial",
                 "J1 r1 result · stage: branch", "J1 outcome · passed",
                 "J2 dispatched · one (t1)", "J2 failed · compilation",
                 "J3 dispatched · three", "J3 dropped", "J4 dispatched · four")
        p = self.project()
        s = stats.Summary([p], DAY, DAY)
        self.assertEqual([s.count[k] for k in stats.STATES], [4, 1, 1, 1, 0])
        self.assertEqual(s.count["open"], 1)
        self.assertEqual(s.by["Role"]["maker"]["done"], 1)
        self.assertEqual(s.by["Launcher"]["small"]["started"], 1)
        self.assertEqual(s.count["never judged"], 1)
        self.assertEqual(s.times, [])

    def test_person_only_and_supersession(self):
        self.log("J1 r1 result · stage: branch", 'J1 r1 decision · "yes" (the person, 4 Feb)',
                 "J1 r1 tell · history · superseded by J2 r1",
                 "J2 r1 result · stage: trial", 'J2 r1 decision · "yes" (the root, 4 Feb)',
                 "J3 r1 result · stage: trial", 'J3 r1 read · "yes" (the person, 4 Feb)',
                 "J4 r1 result · stage: branch", "D5 asked · from: J4 r1",
                 'D5 decided · "Blue 4" (the person, 4 Feb)',
                 "J5 r1 result · stage: trial", 'J5 r1 decision · "no" (the person, 4 Feb)',
                 "J5 r2 result · stage: branch", 'J5 r2 decision · "yes" (the person, 4 Feb)',
                 "J6 r1 result · stage: branch", 'J6 r1 decision · "hate both" (the person, 4 Feb)',
                 "J7 r1 result · stage: branch", 'J7 decision · "yes, push" (the person, 4 Feb)')
        p = self.project()
        s = stats.Summary([p], DAY, DAY)
        self.assertEqual([s.count[k] for k in stats.VERDICTS], [1, 1, 0, 1, 2, 2])
        self.assertEqual(s.rounds, {2: 1})

    def test_acceptance_with_changes_waits_for_a_personal_verdict_on_the_next_job(self):
        self.log("J8 r1 result · stage: branch", "P8 asked · from: J8 r1",
                 'P8 decided · "absolutely loved it! only two notes" (the person, 4 Feb)',
                 "J9 authorised · changes after J8", "J9 r1 result · stage: branch")
        p = self.project()
        self.assertEqual(p.jobs["J8"].verdict(p.jobs), ("changes asked", 1))
        self.log('J9 r1 decision · "yes" (the person, 5 Feb)', day=DAY + timedelta(days=1))
        p = self.project()
        self.assertEqual(p.jobs["J8"].verdict(p.jobs), ("after changes", 2))

    def test_date_window_cross_midnight_four_hours_and_both_kinds_of_question(self):
        self.log("[19:00] J8 authorised · work", "J8 dispatched · maker", "23:40 D2 asked · size",
                 "D2 asked · same question", "P2 asked · drive", "D4 asked · colour", "D6 asked · type")
        later = DAY + timedelta(days=1)
        self.log("00:01 J8 r1 result · stage: branch", 'D2 decided · "small" (the person, 5 Feb 00:10)',
                 "P2 settled by the root · existing choice", "D4 deferred · later", "D6 same as D2", day=later)
        p = self.project()
        s = stats.Summary([p], DAY, DAY)
        self.assertEqual((s.count["D"], s.count["P"], s.count["root"], s.count["waiting"]), (2, 1, 1, 1))
        self.assertEqual(s.waits, [1800])
        s = stats.Summary([p], later, later)
        self.assertEqual(s.times, [18060])
        self.assertEqual(s.count["four"], 1)
        self.assertEqual(s.count["started"], 0)

    def test_marks_are_manual_and_estimates_do_not_duplicate_them(self):
        self.log("J1 correction · wrong fact", "Correction · 12:34:00 · noise · sure",
                 "Correction · 12:34:00 · noise · sure", "Correction · 12:36:00 · slow · unsure")
        file = self.home / ".local/state/hivemind/stats/bbb222.tsv"
        file.parent.mkdir(parents=True)
        file.write_text("2025-02-04T12:34:00\tnoise\tsure\n2025-02-04T15:00:00\tmisread\tsure\n")
        s = stats.Summary([self.project()], DAY, DAY)
        self.assertEqual(s.marks, {"noise": 1, "misread": 1, "unsure": 1})
        self.assertIn("2*", s.top("all"))

    def test_person_and_envelopes_are_separate(self):
        p = self.project().sessions
        for i, text in enumerate([MSG, "a thought", "<hc>notice</hc>", "[Pasted text #4]", "<system-reminder>",
                                  "This session is being continued", "a second thought", '<hc from="t9 other">note</hc>']):
            p.input(NOW, "root", text, i+1)
            p.input(NOW, "root", text)
            p.input(NOW + timedelta(minutes=2), "root", text, i+1)
        self.assertEqual(p.events[DAY, "human"], 2)
        self.assertEqual(p.events[DAY, "sent"], 1)
        self.assertEqual(p.events[DAY, "needed"], 1)

    def test_shared_transcripts_only_open_the_matched_personal_id_and_no_inner_links(self):
        self.log("J1 dispatched · maker")
        store = self.home / ".claude-demo"
        shared = self.home / "shared"
        store.mkdir()
        (store / "projects").symlink_to(shared)
        folder = shared / re.sub("[^A-Za-z0-9]", "-", str(self.root))
        row = dict(project=str(self.root), sessionId="our-id", display=MSG, timestamp=NOW.timestamp()*1000)
        write(store / "history.jsonl", [row, dict(row, display="a thought"), dict(row, sessionId="alien", display="ordinary"),
                                        dict(row, sessionId="link"), dict(row, sessionId="other", project=str(self.home / "other"))])
        reply = dict(type="assistant", timestamp=NOW.isoformat(),
                     message=dict(id="m1", usage=dict(input_tokens=20, output_tokens=8, cache_read_input_tokens=3)))
        ours = write(folder / "our-id.jsonl", [reply, reply])
        alien = write(folder / "alien.jsonl", [reply])
        (folder / "link.jsonl").symlink_to(alien)
        write(folder / "other.jsonl", [reply])
        opened, original = [], Path.open

        def guard(path, *args, **kwargs):
            if path.is_relative_to(shared):
                opened.append(path)
            return original(path, *args, **kwargs)

        p = self.project()
        with mock.patch.object(Path, "open", guard):
            sessions.read_sessions(self.home, [p], self.root.parent, "demo")
        self.assertEqual(opened, [ours])
        self.assertEqual(p.sessions.tokens[DAY, "root"], 31)
        self.assertEqual(p.sessions.events[DAY, "human"], 1)

    def test_codex_cumulative_totals_and_rollout_scope(self):
        self.log("J1 dispatched · maker")
        store = self.home / ".codex-demo"
        path = write(store / "sessions" / "one.jsonl",
                     [dict(timestamp=NOW.isoformat(), payload=dict(type="token_count", info=dict(total_token_usage=dict(total_tokens=n))))
                      for n in (50, 50, 95)])
        write(store / "history.jsonl", [dict(session_id="one", ts=NOW.timestamp(), text="hello")] * 2)
        db = sqlite3.connect(store / "state_1.sqlite")
        db.execute("create table threads(id,cwd,rollout_path,first_user_message,created_at,updated_at,tokens_used)")
        for key, cwd in [("one", self.root), ("alien", self.home / "elsewhere")]:
            db.execute("insert into threads values (?,?,?,?,?,?,?)", (key, str(cwd), str(path), MSG, 0, 0, 0))
        db.commit()
        db.close()
        p = self.project()
        sessions.read_sessions(self.home, [p], self.root.parent, "demo")
        self.assertEqual(p.sessions.tokens[DAY, "root"], 95)
        self.assertEqual(p.sessions.events[DAY, "human"], 1)

    def test_counts_survive_reread_and_are_invalidated_by_an_append(self):
        self.log("J1 dispatched · j1-postcards · maker")
        store = self.home / ".claude-demo"
        cwd = self.home / "personal/worktrees/j1-postcards"
        row = dict(project=str(cwd), sessionId="one", display=MSG, timestamp=NOW.timestamp()*1000)
        write(store / "history.jsonl", [row])
        folder = store / "projects" / re.sub("[^A-Za-z0-9]", "-", str(cwd))
        reply = dict(type="assistant", timestamp=NOW.isoformat(),
                     message=dict(id="m1", usage=dict(input_tokens=13), content="PRIVATE"))
        path = write(folder / "one.jsonl", [reply, reply])

        def count():
            p = self.project()
            sessions.read_sessions(self.home, [p], self.root.parent, "demo")
            return p.sessions.tokens[DAY, "maker"]

        self.assertEqual(count(), 13)
        with mock.patch.object(sessions, "transcript", side_effect=AssertionError):
            self.assertEqual(count(), 13)
        with path.open("a") as f:
            f.write(json.dumps(dict(reply, message=dict(id="m2", usage=dict(output_tokens=4)))) + "\n")
        self.assertEqual(count(), 17)
        data = next(self.cache.rglob("tokens.json")).read_text()
        for word in ("PRIVATE", "postcards", "one.jsonl", "m1", "maker"):
            self.assertNotIn(word, data)

    def test_shared_run_logs_use_session_writes_without_repeating_prose(self):
        self.log("J1 dispatched · maker", "J1 r1 result · stage: branch")
        p = self.project()
        p.sessions.write(NOW, 'coordinator log "J1 dispatched · maker"')
        p.sessions.write(NOW + timedelta(seconds=2), 'grep "J1 r1 result · stage: branch"')
        p.sessions.write(NOW + timedelta(minutes=5), 'coordinator log "J1 r1 result · stage: branch"')
        p.sessions.times(p.entries)
        self.assertEqual(p.jobs["J1"].seconds, 300)

    def test_cli_does_not_read_worktree_copies_or_print_the_log(self):
        self.log("J3 dispatched · PRIVATE", "J3 r1 result · stage: branch · what: PRIVATE")
        copy = self.home / "personal/worktrees/copy"
        copy.mkdir(parents=True)
        (copy / "worker-log-2025-02-04.md").write_text("J4 dispatched · PRIVATE")
        for args in (["2025-02-04"], ["all", "--details"]):
            done = subprocess.run([sys.executable, "-I", str(BIN / "coordinator"), "stats", *args],
                                  env=dict(os.environ, HOME=str(self.home), HC_TERMINAL_ID=""), capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("started 1", done.stdout)
            self.assertIn("your messages ~?", done.stdout)
            self.assertNotIn("PRIVATE", done.stdout)
            self.assertNotIn("J4", done.stdout)


if __name__ == "__main__":
    unittest.main()
