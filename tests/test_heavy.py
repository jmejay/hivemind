"""Tests for bin/heavy, the queue for heavy jobs. Stdlib only, offline.

Most run a copy of the script, in real processes, with false readings of the load, the memory and the disk, short
waiting times and a queue of its own in a throwaway folder. Nobody's real queue is read or changed.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

from test_hivemind import ROLES, SRC, Base

HEAVY = SRC / "bin" / "heavy"
os.environ.pop("HIVEMIND_HEAVY_TURN", None)  # these tests may themselves be run as a heavy job
signal.signal(signal.SIGINT, signal.default_int_handler)  # or with &, which makes a shell turn this signal off for them
GB = 1 << 30
ROOMY = {"cores": 12, "load": 1.0, "busy": 1.0, "memory": [20 * GB, 32 * GB], "disk": [200 * GB, 500 * GB]}
MAIN = 'if __name__ == "__main__":'
FALSE = """\
def _false(name):
    with open({readings!r}) as file:
        value = json.load(file).get(name)
    if value is None:
        raise OSError("no such reading")
    return value
def read_cores(): return _false("cores")
def read_load(): return _false("load")
def busy_cores(samples, cores):
    with open({readings!r}) as file:
        return json.load(file).get("busy")
FIRST = 0
def read_memory(): return tuple(_false("memory"))
def read_disk(folder): return tuple(_false("disk"))
_decide = why_not
def why_not(*words):
    answer = _decide(*words)
    time.sleep({think!r})
    return answer
FOLDER, POLL, PATIENCE, AGED, STALE, REMIND = {folder!r}, 0.05, {patience!r}, {aged!r}, {stale!r}, {remind!r}


"""


def load_module():
    loader = importlib.machinery.SourceFileLoader("heavy_under_test", str(HEAVY))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("heavy_under_test", loader))
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = keep
    return module


class DecisionTest(unittest.TestCase):
    """May this job start now? The rule by itself, without processes or a clock."""

    @classmethod
    def setUpClass(cls):
        cls.heavy = load_module()

    def job(self, pid: int, cores: int = 1, age: float = 0, urgent: bool = False, runs: float | None = None) -> dict:
        """A job that came `age` seconds ago, and has been running for `runs` seconds, or waits."""
        now = 1_000_000.0
        return {"pid": pid, "cores": cores, "urgent": urgent, "since": now - age, "cwd": "/", "words": f"job {pid}",
                "started": None if runs is None else now - runs, "beat": now}

    def why(self, job: dict, others: list = (), hold: dict | None = None, **readings) -> str:
        return self.heavy.why_not(job, [job, *others], {**ROOMY, **readings}, hold, 1_000_000.0)[0]

    def note(self, job: dict, others: list = (), **readings) -> str:
        return self.heavy.why_not(job, [job, *others], {**ROOMY, **readings}, None, 1_000_000.0)[1]

    def test_with_room_it_starts_and_without_it_says_what_is_short(self):
        self.assertEqual(self.why(self.job(1)), "")
        for readings, word in (({"busy": 11.5}, "cores are busy"), ({"memory": [1 * GB, 32 * GB]}, "memory"),
                               ({"disk": [3 * GB, 500 * GB]}, "disk"), ({"load": 37.0}, "load")):
            with self.subTest(word):
                self.assertIn(word, self.why(self.job(1), **readings))

    def test_the_limits_go_by_the_size_of_the_computer(self):
        small = {"cores": 2, "load": 4, "busy": 0.5, "memory": [2 * GB, 8 * GB], "disk": [3 * GB, 20 * GB]}
        self.assertEqual(self.why(self.job(1), **small), "")
        self.assertIn("busy", self.why(self.job(1), **{**small, "busy": 1.5}))
        self.assertIn("load", self.why(self.job(1), **{**small, "load": 7}))

    def test_idle_processor_time_decides_and_the_load_is_only_a_high_ceiling(self):
        """Threads that wake and wait, such as a system's own photo analysis, raise the load and take few cores."""
        self.assertEqual(self.why(self.job(1), load=25.0, busy=8.0), "")
        self.assertIn("busy", self.why(self.job(1), load=1.0, busy=11.5))  # the load has yet to show it

    def test_there_are_a_few_places_and_never_all_cores(self):
        runs = [self.job(n, runs=600) for n in range(2, 9)]
        self.assertEqual(self.why(self.job(1), runs), "")
        self.assertIn("places", self.why(self.job(1), runs + [self.job(9, runs=600)]))

    def test_urgent_goes_before_normal_and_then_the_oldest(self):
        normal, later, urgent = self.job(1, age=60), self.job(2, age=30), self.job(3, age=5, urgent=True)
        everyone = [normal, later, urgent]
        self.assertEqual(self.why(urgent, [normal, later]), "")
        self.assertIn("1 ", self.why(normal, [later, urgent]))
        self.assertIn("2 ", self.why(later, [normal, urgent]))
        self.assertEqual(sorted(everyone, key=lambda job: self.heavy.turn(job, 1_000_000.0)), [urgent, normal, later])

    def test_a_normal_job_that_waited_long_enough_goes_before_newer_urgent_ones(self):
        old, urgent = self.job(1, age=self.heavy.AGED + 1), self.job(2, age=60, urgent=True)
        self.assertEqual(self.why(old, [urgent]), "")
        self.assertIn("before", self.why(urgent, [old]))

    def test_a_big_job_at_the_head_keeps_the_small_ones_behind_it_back(self):
        big, small, running = self.job(1, cores=6, age=60), self.job(2, age=5), self.job(3, cores=3, runs=600)
        self.assertIn("places", self.why(big, [small, running]))
        self.assertIn("before", self.why(small, [big, running]))
        self.assertEqual(self.why(big, [small]), "")

    def test_a_job_bigger_than_all_places_still_gets_its_turn(self):
        self.assertIn("busy", self.why(self.job(1, cores=99, age=5), busy=6.0))
        self.assertEqual(self.why(self.job(1, cores=99)), "")
        self.assertEqual(self.why(self.job(1, cores=99, age=self.heavy.PATIENCE + 1), busy=6.0), "")

    def test_what_started_a_moment_ago_counts_before_the_processor_time_shows_it(self):
        self.assertEqual(self.why(self.job(1), busy=10.0), "")
        self.assertIn("just started", self.why(self.job(1), [self.job(2, runs=0), self.job(3, runs=1)], busy=10.0))
        self.assertEqual(self.why(self.job(1), [self.job(2, runs=600), self.job(3, runs=600)], busy=10.0), "")
        self.assertIn("memory", self.why(self.job(1), [self.job(2, cores=3, runs=1)], memory=[6 * GB, 32 * GB]))
        self.assertEqual(self.why(self.job(1), [self.job(2, cores=3, runs=600)], memory=[6 * GB, 32 * GB]), "")

    def test_other_programs_never_hold_it_for_ever_and_it_says_that_it_is_them(self):
        new, waited = self.job(1, age=5), self.job(1, age=self.heavy.PATIENCE + 1)
        for short, word in (({"busy": 12.0}, "12.0 of 12 cores"), ({"load": 90.0}, "load"), ({"memory": [0, 32 * GB]}, "memory"),
                            ({"disk": [0, 500 * GB]}, "disk")):
            with self.subTest(word):
                why = self.why(new, **short)
                for needed in (word, "other programs", "at the latest"):
                    self.assertIn(needed, why)
                self.assertEqual(self.why(waited, **short), "")
                self.assertIn(word, self.note(waited, **short))
                self.assertIn("Heavy jobs hold 2 of 8", self.why(waited, [self.job(2, cores=2, runs=600)], **short))  # one at a time

    def test_busy_time_is_a_mean_over_a_while_and_survives_a_counter_that_starts_again(self):
        heavy, ticks, clock = self.heavy, [], [100.0]
        keep = heavy.read_ticks, heavy.time.monotonic
        self.addCleanup(lambda: (setattr(heavy, "read_ticks", keep[0]), setattr(heavy.time, "monotonic", keep[1])))
        heavy.read_ticks, heavy.time.monotonic = lambda: ticks[-1], lambda: clock[0]
        samples = []
        ticks.append(((1 << 32) - 100, 500, 0, 0))  # idle first, then the kinds of work
        self.assertIsNone(heavy.busy_cores(samples, 12))
        clock[0] += heavy.FIRST / 2
        self.assertIsNone(heavy.busy_cores(samples, 12), "too short to go by")
        clock[0] += heavy.WINDOW / 2
        ticks.append((200, 700, 100, 0))  # 300 idle and 300 at work since the first
        self.assertEqual(heavy.busy_cores(samples, 12), 6.0)
        clock[0] += heavy.WINDOW
        ticks.append((800, 700, 100, 0))  # only idle since then: what is older than the window is forgotten
        self.assertEqual(heavy.busy_cores(samples, 12), 0.0)
        heavy.read_ticks = lambda: (_ for _ in ()).throw(OSError("no"))
        self.assertIsNone(heavy.busy_cores(samples, 12))

    def test_the_real_busy_time_is_between_none_and_all_cores(self):
        samples = []
        self.heavy.busy_cores(samples, 12)
        time.sleep(1.5)
        busy = self.heavy.busy_cores(samples, 12)
        self.assertIsNotNone(busy)
        self.assertTrue(0 <= busy <= 12, busy)

    def test_without_a_reading_one_runs_at_a_time_and_it_says_which_is_missing(self):
        for name, word in (("busy", "processor time"), ("load", "load"), ("memory", "memory"), ("disk", "disk"), ("cores", "cores")):
            with self.subTest(name):
                self.assertEqual(self.why(self.job(1), **{name: None}), "")
                self.assertIn(word, self.note(self.job(1), **{name: None}))
                self.assertIn(word, self.why(self.job(1), [self.job(2, runs=600)], **{name: None}))
        self.assertIn("disk", self.why(self.job(1), busy=None, disk=[1 * GB, 500 * GB]))  # what can be read still counts

    def test_on_hold_nothing_starts_whoever_it_is(self):
        hold = {"since": 999_000.0, "why": "playing"}
        for job in (self.job(1), self.job(1, urgent=True), self.job(1, age=99_999)):
            self.assertIn("playing", self.why(job, hold=hold))

    def test_a_waiting_job_that_was_suspended_keeps_nobody_back(self):
        asleep = self.job(1, age=60)
        asleep["beat"] -= self.heavy.STALE + 1
        self.assertEqual(self.why(self.job(2), [asleep]), "")

    def test_the_real_readings_are_to_be_had_on_this_computer(self):
        readings = self.heavy.read_all(str(SRC), [])
        for name in set(ROOMY) - {"busy"}:
            self.assertIsNotNone(readings[name], name)
        for free, total in (readings["memory"], readings["disk"]):
            self.assertTrue(0 <= free <= total and total > GB, (free, total))

    def test_linux_memory_is_read_from_its_own_page(self):
        page = "MemTotal:       16384000 kB\nMemFree:          500000 kB\nMemAvailable:    8192000 kB\n"
        self.assertEqual(self.heavy.meminfo(page), (8192000 * 1024, 16384000 * 1024))
        with self.assertRaises(ValueError):
            self.heavy.meminfo("MemTotal: 16384000 kB\n")  # an old kernel: say so, never guess


class HeavyCase(Base):
    """The whole command in real processes, with false readings."""

    def setUp(self):
        super().setUp()
        self.readings = self.box.root / "readings.json"
        self.folder = self.box.root / "queue"
        self.out = self.box.root / "out"
        self.out.mkdir()
        self.started: list[subprocess.Popen] = []
        self.addCleanup(self.end_all)
        self.read(**ROOMY)
        self.script = self.copy()

    def copy(self, patience: float = 600, aged: float = 1800, stale: float = 60, remind: float = 600, think: float = 0) -> Path:
        text = HEAVY.read_text()
        self.assertEqual(text.count(MAIN), 1)
        false = FALSE.format(readings=str(self.readings), folder=str(self.folder), patience=patience, aged=aged,
                             stale=stale, remind=remind, think=think)
        script = self.box.root / "heavy"
        script.write_text(text.replace(MAIN, false + MAIN))
        script.chmod(0o755)
        return script

    def read(self, **readings) -> None:
        """Change what the next look finds."""
        now = json.loads(self.readings.read_text()) if self.readings.exists() else {}
        temp = self.readings.with_suffix(".new")
        temp.write_text(json.dumps({**now, **readings}))
        os.replace(temp, self.readings)

    def start(self, *words: str, **more) -> subprocess.Popen:
        done = subprocess.Popen([str(self.script), *words], cwd=self.box.work, env={**os.environ, **more.pop("env", {})},
                                stdin=more.pop("stdin", subprocess.DEVNULL), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, **more)
        self.started.append(done)
        return done

    def run_it(self, *words: str, **more) -> subprocess.CompletedProcess:
        return subprocess.run([str(self.script), *words], cwd=self.box.work, capture_output=True, text=True, timeout=30, **more)

    def job(self, name: str, *options: str) -> subprocess.Popen:
        """A job that writes `+name`, runs until `self.end(name)`, and writes `-name`."""
        story, end = self.out / "story", self.out / f"end-{name}"
        return self.start(*options, "--", "sh", "-c", f"echo +{name} >> {shlex.quote(str(story))}; "
                          f"while [ ! -e {shlex.quote(str(end))} ]; do sleep 0.05; done; echo -{name} >> {shlex.quote(str(story))}")

    def end(self, *names: str) -> None:
        for name in names:
            (self.out / f"end-{name}").touch()

    def story(self) -> list[str]:
        path = self.out / "story"
        return path.read_text().split() if path.exists() else []

    def until(self, true, what: str = "", seconds: float = 20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if true():
                return
            time.sleep(0.02)
        self.fail(f"it never came to this: {what}\n{self.story()}\n{self.run_it('status').stdout}")

    def until_waiting(self, number: int) -> None:
        self.until(lambda: f"Waits ({number})" in self.run_it("status").stdout, f"{number} waiting")

    def still(self, seconds: float = 0.6) -> list[str]:
        """What has run, after enough looks for a mistake to show."""
        time.sleep(seconds)
        return self.story()

    def end_all(self) -> None:
        for each in self.started:
            if each.poll() is None:
                each.kill()
            each.communicate()
        for path in self.out.glob("*"):
            path.unlink()


class RunTest(HeavyCase):
    def test_with_room_the_command_runs_as_if_heavy_were_not_there(self):
        done = self.run_it("--", "sh", "-c", 'cat; echo "to err" >&2; printf "%s|" "$@"; exit 7', "sh", "a b", "--", "$x", "",
                           input="from in\n")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (7, "from in\na b|--|$x||", "to err\n"))

    def test_the_command_gets_the_environment_as_it_was(self):
        """python3 itself sets some: LC_CTYPE, and on a Mac the one from Apple adds CPATH, SDKROOT and others."""
        shell = [sys.executable, "-I", "-S", "-B", "-c", "import os; print(sorted(os.environ.items()))"]
        for name, env in (("its own python", {"PATH": os.environ["PATH"]}), ("the system's", {"PATH": "/usr/bin:/bin"}),
                          ("set by the person", {"PATH": "/usr/bin:/bin", "CPATH": "/mine", "SDKROOT": "", "LC_ALL": "C",
                                                 "LC_CTYPE": "C", "MANPATH": "a b\nc'd\"$HOME"})):
            with self.subTest(name):
                plain = subprocess.run(["/bin/sh", "-c", 'exec "$@"', "sh", *shell], env=env, cwd=self.box.work, capture_output=True, text=True)
                heavy = subprocess.run([str(self.script), "--", *shell], env=env, cwd=self.box.work, capture_output=True, text=True)
                self.assertEqual(heavy.returncode, 0, heavy.stderr)
                both = [dict(eval(done.stdout)) for done in (plain, heavy)]
                turn = both[1].pop("HIVEMIND_HEAVY_TURN", None)
                self.assertTrue(turn)
                for each in both:
                    each.pop("_", None)
                self.assertEqual(both[1], both[0])

    def test_a_command_that_is_not_there_is_told_at_once_and_takes_no_place(self):
        self.read(busy=12)
        done = self.run_it("--", "no-such-command-here")
        self.assertEqual(done.returncode, 127)
        self.assertIn("no-such-command-here", done.stderr)

    def test_without_the_two_dashes_it_runs_nothing(self):
        for words in (("echo", "hello"), (), ("--",), ("--cores", "0", "--", "true"), ("--cores", "x", "--", "true"),
                      ("status", "--", "true")):
            with self.subTest(words):
                done = self.run_it(*words)
                self.assertEqual((done.returncode, done.stdout), (64, ""))
                self.assertIn("heavy -- ", done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_a_signal_reaches_the_command_itself(self):
        ready = self.out / "ready"
        running = self.start("--", "sh", "-c", f"trap 'echo got it; exit 9' USR1; touch {shlex.quote(str(ready))}; while :; do sleep 0.05; done")
        self.until(ready.exists, "it runs")
        running.send_signal(signal.SIGUSR1)
        self.assertEqual((running.communicate(timeout=20)[0], running.returncode), ("got it\n", 9))

    def test_a_command_ended_by_a_signal_is_seen_to_be(self):
        for number in (signal.SIGTERM, signal.SIGKILL, signal.SIGINT, signal.SIGPIPE):
            with self.subTest(number):
                done = self.run_it("--", "sh", "-c", f"kill -{int(number)} $$")
                self.assertEqual(done.returncode, -number)

    def test_a_signal_ends_one_that_waits_and_the_next_moves_up(self):
        self.read(busy=12)
        first = self.job("first")
        self.until_waiting(1)
        second = self.job("second")
        self.until_waiting(2)
        first.send_signal(signal.SIGINT)
        self.assertEqual(first.wait(20), -signal.SIGINT)
        self.assertNotIn("Traceback", first.stderr.read())
        self.until_waiting(1)
        self.read(busy=1)
        self.until(lambda: self.story() == ["+second"], "the second runs")
        self.end("second")
        self.assertEqual(second.wait(20), 0)

    def test_heavy_within_heavy_does_not_wait_for_itself(self):
        self.read(cores=2)  # one place
        for inner in ([str(self.script), "--", "echo", "inner"],
                      ["sh", "-c", f"{shlex.quote(str(self.script))} -- echo inner; exit 3"]):
            with self.subTest(inner[0]):
                done = self.run_it("--", *inner)
                self.assertEqual((done.stdout, done.stderr), ("inner\n", ""))
        self.assertEqual(done.returncode, 3)

    def test_asking_from_within_a_heavy_job_does_not_cost_it_its_place(self):
        done = self.run_it("--", "sh", "-c", f"exec {shlex.quote(str(self.script))} -- sh -c '{self.script} status; {self.script} status'")
        self.assertEqual(done.stdout.count("Runs (1)"), 2, done.stdout)

    def test_a_turn_that_is_over_is_no_way_in(self):
        turn = self.run_it("--", "sh", "-c", "echo $HIVEMIND_HEAVY_TURN").stdout.strip()
        self.read(busy=12)
        for old in (turn, "job-1-1", "../../etc/hosts"):
            late = self.start("--", "echo", "ran", env={"HIVEMIND_HEAVY_TURN": old})
            self.assertIn("waits", late.stderr.readline(), old)
            late.kill()

    def test_it_ends_no_process(self):
        self.assertNotIn("kill", HEAVY.read_text())


class WaitTest(HeavyCase):
    def test_without_room_it_says_so_at_once_and_starts_by_itself(self):
        for name, full in (("busy", 12), ("memory", [0, 32 * GB]), ("disk", [0, 500 * GB])):
            with self.subTest(name):
                self.read(**{**ROOMY, name: full})
                waits = self.start("--", "sh", "-c", "echo ran; exit 5")
                line = waits.stderr.readline()
                self.assertIn("heavy: waits", line)
                self.assertIn(name, line)
                self.assertIn("starts by itself", line)
                time.sleep(0.4)
                self.assertIsNone(waits.poll())
                self.read(**ROOMY)
                out, err = waits.communicate(timeout=20)
                self.assertEqual((out, waits.returncode), ("ran\n", 5))
                self.assertEqual(len(err.splitlines()), 1, err)  # that it starts, and after how long
                self.assertIn("starts now", err)

    def test_one_that_waits_long_says_so_again(self):
        self.script = self.copy(remind=0.3)
        self.read(busy=12)
        waits = self.start("--", "true")
        lines = [waits.stderr.readline() for _ in range(3)]
        self.assertTrue(all("heavy: " in line and "busy" in line for line in lines), lines)

    def test_urgent_first_and_then_by_age(self):
        self.read(cores=2, busy=0)  # one place
        self.job("running")
        self.until(lambda: self.story() == ["+running"])
        for number, (name, options) in enumerate((("old", ()), ("new", ()), ("urgent", ("--urgent",))), 1):
            self.job(name, *options)
            self.until_waiting(number)
        for ends, starts in (("running", "urgent"), ("urgent", "old"), ("old", "new")):
            self.end(ends)
            self.until(lambda: self.story()[-1] == f"+{starts}", f"{starts} after {ends}")
        self.end("new")

    def test_a_big_job_gets_its_turn_although_small_ones_keep_coming(self):
        self.read(cores=6, busy=0)  # four places
        for name in ("a", "b", "c"):
            self.job(name)
        self.until(lambda: len(self.story()) == 3)
        self.job("big", "--cores", "4")
        self.until_waiting(1)
        self.job("d")  # there is a place for it, but it came later
        self.until_waiting(2)
        self.assertEqual(len(self.still()), 3)
        self.end("a", "b")
        self.assertNotIn("+big", self.still())
        self.end("c")
        self.until(lambda: "+big" in self.story(), "the big one runs")
        self.assertNotIn("+d", self.still())
        self.end("big")
        self.until(lambda: "+d" in self.story(), "the small one runs")
        self.end("d")

    def test_several_that_see_room_in_the_same_second_do_not_all_start(self):
        for name, readings, fit in (("places", {"cores": 3, "busy": 0}, 2), ("cores", {"cores": 12, "busy": 9.9}, 2)):
            with self.subTest(name):
                self.read(**readings)  # and the reading never moves, as in the first seconds of a real start
                before = len([w for w in self.story() if w[0] == "+"])
                group = [f"{name}{n}" for n in range(6)]
                for each in group:
                    self.job(each)
                self.until_waiting(6 - fit)
                self.assertEqual(len([w for w in self.still() if w[0] == "+"]) - before, fit)
                self.read(**ROOMY)
                self.end(*group)
                self.until(lambda: len([w for w in self.story() if w[0] == "-"]) == before + 6, "all six ran")

    def test_two_that_decide_at_the_same_time_do_not_both_take_the_last_place(self):
        self.script = self.copy(think=0.7)  # between the look and the start
        self.read(cores=2, busy=0)  # one place
        self.job("normal")
        self.until(lambda: list(self.folder.glob("job-*")), "the normal one is in the line")
        self.job("urgent", "--urgent")  # it goes before the normal one, which is just being let through
        self.until(self.story, "one of them runs")
        self.assertEqual(len(self.still(2.5)), 1)
        self.end("normal", "urgent")

    def test_what_cannot_be_read_is_said_and_one_runs_at_a_time(self):
        self.read(load=None, memory=None, disk=None, cores=None, busy=None)
        first = self.job("first")
        self.assertIn("cannot read", first.stderr.readline())
        self.until(lambda: self.story() == ["+first"])
        second = self.job("second")
        self.assertIn("cannot read", second.stderr.readline())
        self.assertEqual(self.still(), ["+first"])
        self.end("first")
        self.until(lambda: self.story()[-1] == "+second", "the second runs")
        self.end("second")

    def test_other_programs_do_not_block_it_for_ever(self):
        self.script = self.copy(patience=0.5)
        self.read(busy=12)
        done = self.run_it("--", "echo", "ran")
        self.assertEqual((done.stdout, done.returncode), ("ran\n", 0))
        self.assertIn("other programs", done.stderr.splitlines()[-1])

    def test_a_suspended_one_keeps_nobody_back(self):
        self.script = self.copy(stale=0.5)
        self.read(busy=12)
        asleep = self.job("asleep")
        self.until_waiting(1)
        asleep.send_signal(signal.SIGSTOP)
        self.addCleanup(asleep.send_signal, signal.SIGCONT)
        self.job("next")
        self.until_waiting(2)
        self.read(busy=1)
        self.until(lambda: "+next" in self.story(), "the next one runs")
        self.end("next", "asleep")


class DeadTest(HeavyCase):
    def test_the_place_of_a_dead_job_is_free_also_when_it_leaves_a_process_behind(self):
        self.read(cores=2, busy=0)  # one place
        pid = self.out / "pid"
        holder = self.start("--", "sh", "-c", f"sleep 60 & echo $! > {shlex.quote(str(pid))}.new; mv {shlex.quote(str(pid))}.new {shlex.quote(str(pid))}; wait")
        self.until(pid.exists)
        left = int(pid.read_text())
        self.addCleanup(lambda: os.kill(left, signal.SIGKILL))
        self.job("next")
        self.until_waiting(1)
        holder.kill()
        holder.wait(20)
        self.until(lambda: self.story() == ["+next"], "the next one runs")
        os.kill(left, 0)  # what it left behind was not touched
        self.end("next")

    def test_what_a_crash_or_a_restart_left_in_the_folder_counts_for_nothing(self):
        self.read(cores=2, busy=0)
        self.folder.mkdir(mode=0o700)
        for name, text in (("job-1-1", json.dumps({"pid": 1, "cores": 9, "urgent": True, "since": 0, "started": 1, "cwd": "/",
                                                    "words": "dead"})), ("job-2-2", ""), ("job-3-3", "{")):
            (self.folder / name).write_text(text)
        done = self.run_it("--", "echo", "ran")
        self.assertEqual((done.stdout, done.stderr), ("ran\n", ""))
        self.assertEqual([p.name for p in self.folder.glob("job-[123]-*")], [])

    def test_a_waiting_job_whose_place_in_the_line_was_cleared_away_takes_it_again(self):
        self.read(busy=12)
        self.job("first")
        self.until_waiting(1)
        for path in self.folder.iterdir():
            path.unlink()
        self.until_waiting(1)
        self.read(busy=1)
        self.until(lambda: self.story() == ["+first"])
        self.end("first")

    def test_a_folder_that_is_not_this_users_own_is_refused(self):
        self.folder.mkdir(mode=0o777)
        self.folder.chmod(0o777)
        opened = self.run_it("--", "echo", "ran")
        self.folder.rmdir()
        elsewhere = self.box.root / "elsewhere"
        elsewhere.mkdir(mode=0o700)
        self.folder.symlink_to(elsewhere)
        for done in (opened, self.run_it("--", "echo", "ran"), self.run_it("hold")):
            self.assertEqual((done.returncode, done.stdout), (73, ""))
            self.assertIn(str(self.folder), done.stderr)
            self.assertNotIn("Traceback", done.stderr)


class HoldTest(HeavyCase):
    def test_on_hold_running_ones_go_on_and_new_ones_wait_until_it_is_ended(self):
        running = self.job("running")
        self.until(lambda: self.story() == ["+running"])
        held = self.run_it("hold", "playing", "until", "nine")
        self.assertEqual(held.returncode, 0, held.stderr)
        self.assertIn("heavy resume", held.stdout)
        waits = self.job("new", "--urgent")
        self.assertIn("playing until nine", waits.stderr.readline())
        self.end("running")
        self.assertEqual(running.wait(20), 0)
        self.assertEqual(self.still(), ["+running", "-running"])
        self.assertIn("playing until nine", self.run_it("status").stdout)
        self.assertEqual(self.run_it("resume").returncode, 0)
        self.until(lambda: self.story()[-1] == "+new", "the new one runs")
        self.end("new")
        self.assertIn("no hold", self.run_it("resume").stdout.lower())

    def test_a_hold_says_which_jobs_still_run_and_in_which_order_to_end_them_and_leaves_them_running(self):
        running = self.start("--", "sleep", "60")
        self.until(lambda: "Runs (1)" in self.run_it("status").stdout, "it runs")
        said = self.run_it("hold", "playing").stdout
        self.assertIn(f"  process {running.pid}: sleep 60  (in ", said)
        self.assertIn("the script first and then the program it runs", said)
        self.assertIsNone(running.poll())
        running.kill()
        running.wait(20)
        self.assertNotIn("process", self.run_it("hold", "playing").stdout)

    def test_a_hold_outlives_the_command_that_set_it_and_an_unreadable_one_still_holds(self):
        self.run_it("hold")
        (self.folder / "hold").write_text("{")
        self.assertIn("hold", self.start("--", "true").stderr.readline())


class StatusTest(HeavyCase):
    def test_it_says_what_runs_what_waits_and_why(self):
        empty = self.run_it("status")
        self.assertEqual(empty.returncode, 0, empty.stderr)
        for needed in ("12 cores", "1.0 of them busy", "load 1.0", "8 places", "Runs (0)", "Waits (0)"):
            self.assertIn(needed, empty.stdout)
        self.job("one", "--cores", "3")
        self.until(lambda: self.story() == ["+one"])
        self.read(busy=11.9)
        self.start("--urgent", "--", "sleep", "7")
        self.until_waiting(1)
        self.start("--", "sleep", "8")
        self.until_waiting(2)
        text = self.run_it("status").stdout
        runs, waits = text.split("Waits (2)")
        self.assertIn("3 of 8 places taken", runs)
        self.assertIn("3 cores", runs.split("Runs (1)")[1])
        first, second = [line for line in waits.splitlines() if "sleep" in line]
        self.assertIn("urgent", first)
        self.assertIn("sleep 7", first)
        self.assertIn("busy", waits.split("sleep 7")[1].split("sleep 8")[0])
        self.assertIn("before", waits.split("sleep 8")[1])
        self.end("one")

    def test_it_says_what_it_cannot_read(self):
        self.read(memory=None, load=None)
        text = self.run_it("status").stdout
        self.assertIn("load not to be read", text)
        self.assertIn("memory not to be read", text)


class InstalledTest(Base):
    def test_every_worker_who_runs_things_is_told_of_it_by_its_full_path(self):
        self.installed()
        script = self.box.data / "bin" / "heavy"
        self.assertEqual(script.read_bytes(), HEAVY.read_bytes())
        self.assertTrue(os.access(script, os.X_OK))
        for role in ROLES:
            text = (self.box.templates / f"{role}.md").read_text()
            if role == "visual-reviewer":  # blind: it runs nothing
                self.assertNotIn("heavy", text)
                continue
            self.assertIn(f"`{script} -- <command>`", text, role)
            rule = next(line for line in text.splitlines() if str(script) in line)
            for needed in ("in the background", "not a hang", "--cores"):
                self.assertIn(needed, rule, role)
        self.assertNotIn("{heavy}", "".join(p.read_text() for p in self.box.templates.glob("*.md")))

    def test_the_coordinator_the_root_and_the_readme_know_the_command(self):
        skill = (SRC / "skills" / "coordinate" / "SKILL.md").read_text()
        guide = (SRC / "agent.md").read_text()
        for needed in ("heavy status", "heavy hold", "heavy resume"):
            self.assertIn(needed, skill)
            self.assertIn(needed, guide)
        self.assertIn("`bin/heavy`", (SRC / "README.md").read_text())

    def test_the_help_has_every_switch_and_command(self):
        done = subprocess.run([str(HEAVY), "--help"], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        for needed in ("heavy -- ", "--cores", "--urgent", "heavy status", "heavy hold", "heavy resume"):
            self.assertIn(needed, done.stdout)


if __name__ == "__main__":
    unittest.main()
