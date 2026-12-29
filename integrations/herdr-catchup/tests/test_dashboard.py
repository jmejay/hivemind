"""Tests for the helper that opens what a project declared for its results (mods/hm-catchup/dashboard.py). Stdlib only, offline.

Nothing here opens anything: `open` and `glow` are stand-ins that write down how they were called, and are the only ones on
the path. The launchers are scripts made for a test, in repositories made for a test.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).resolve().parents[1] / "mods" / "hm-catchup" / "dashboard.py"
STAND_IN = """#!/bin/sh
for word in "$(basename "$0")" "$@"; do printf '%s\\0' "$word" >> "$CALLS"; done
printf '\\n' >> "$CALLS"
[ ! -e "$CALLS.fail" ] || { echo "no application knows how to open it" >&2; exit 1; }
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(os.path.realpath(tempfile.mkdtemp(prefix="hm")))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.project, self.gallery, self.jobs, self.bin = (self.root / name for name in ("nettle", "gallery", "jobs", "bin"))
        for folder in (self.project, self.gallery, self.jobs, self.bin, self.root / "home"):
            folder.mkdir()
        self.calls = self.root / "calls"
        for name in ("open", "glow"):
            (self.bin / name).write_text(STAND_IN)
            (self.bin / name).chmod(0o755)
        for name in ("python3", "git"):  # and nothing else that could show something
            (self.bin / name).symlink_to(shutil.which(name))
        self.env = {"HOME": str(self.root / "home"), "PATH": f"{self.bin}:/usr/bin:/bin", "TMPDIR": str(self.root), "CALLS": str(self.calls)}
        self.file = self.root / "nettle.json"

    def put(self, at: Path, text: str = "x") -> Path:
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_text(text)
        return at

    def declare(self, jobs: dict, **more) -> None:
        self.file.write_text(json.dumps({"project": str(self.project), "controller": "t7p", "worktrees": "jobs",
                                         "places": {"gallery": str(self.gallery), "jobs": str(self.jobs)}, "jobs": jobs, **more}))

    def run_helper(self, verb: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["python3", "-I", "-X", "utf8", str(HELPER), verb, "--file", str(self.file), *args], env=self.env, cwd=self.root,
                              capture_output=True, timeout=60)

    def ask(self, verb: str, *args: str) -> dict:
        done = self.run_helper(verb, *args)
        self.assertEqual(done.stderr, b"", done.stderr.decode())
        self.assertEqual(done.stdout.count(b"\n"), 1)
        done.stdout.decode("ascii")  # whatever the locale of the window that asks
        said = json.loads(done.stdout)
        self.assertEqual(done.returncode, 0 if said["ok"] else 1)
        return said

    def show(self) -> dict:
        said = self.ask("show")
        self.assertTrue(said["ok"], said)
        return said

    def press(self, verb: str, key: str, label: str | None = None, id: str | None = None) -> dict:
        """What the panel asks for when a button is pressed: a job, a revision and which button, and never a path."""
        job, rev = key.split(" ")
        if label:
            jobs = self.show()["jobs"]
            id = next(b["id"] for part in ("open", "launch") for b in (jobs.get(key) or jobs[job])[part] if b["label"] == label)
        return self.ask(verb, "--job", job, "--rev", rev, *(["--id", id] if id else []))

    def called(self) -> list[list[str]]:
        text = self.calls.read_text() if self.calls.exists() else ""
        return [line.split("\0")[:-1] for line in text.split("\n") if line]


class ShowTest(Base):
    """What is declared for each job, and only what is really there."""

    def test_a_job_has_its_kind_its_links_in_order_and_what_was_decided(self):
        self.put(self.gallery / "lamps/2--vs-1.html"), self.put(self.jobs / "j3-lamps/docs/report.md")
        self.declare({"J3": {"kind": "Car model", "decided": {"r1": "the person chose 2"},
                             "open": [{"label": "Compare 2 with 1", "path": "gallery/lamps/2--vs-1.html"}, {"label": "Report", "path": "jobs/j3-lamps/docs/report.md"}]}})
        said = self.show()
        self.assertEqual((said["project"], said["controller"], said["problems"]), (str(self.project), "t7p", []))
        job = said["jobs"]["J3"]
        self.assertEqual((job["kind"], [b["label"] for b in job["open"]], job["launch"], job["reveal"], job["decided"], job["gone"]),
                         ("Car model", ["Compare 2 with 1", "Report"], [], "j3-lamps", {"r1": "the person chose 2"}, []))
        self.assertEqual(self.called(), [])

    def test_what_is_not_there_any_more_is_named_and_not_offered(self):
        self.put(self.gallery / "a.html")
        self.declare({"J3": {"open": [{"label": "Old page", "path": "gallery/old.html"}, {"label": "Page", "path": "gallery/a.html"}], "reveal": "jobs/j3-gone"}})
        job = self.show()["jobs"]["J3"]
        self.assertEqual([b["label"] for b in job["open"]], ["Page"])
        self.assertEqual(len(job["gone"]), 2)
        self.assertIn("Old page: gallery/old.html is not there", job["gone"][0])
        self.assertIn("jobs/j3-gone is not there", job["gone"][1])
        self.assertEqual(job["reveal"], "a.html")  # there is still something to show

    def test_a_job_nobody_declared_anything_for_leads_to_its_own_worktree_when_there_is_just_one(self):
        for name in ("j3-lamps", "j30-other", "J4-one", "j4-two", "notes"):
            (self.jobs / name).mkdir()
        self.put(self.jobs / "j5-a-file")
        self.declare({})
        said = self.show()["jobs"]
        self.assertEqual({key: job["reveal"] for key, job in said.items()}, {"J3": "j3-lamps", "J30": "j30-other"})
        self.assertEqual((said["J3"]["kind"], said["J3"]["open"], said["J3"]["launch"]), (None, [], []))

    def test_an_entry_for_one_revision_stands_beside_the_one_for_the_job(self):
        self.put(self.gallery / "1.html"), self.put(self.gallery / "2.html")
        self.declare({"J3": {"open": [{"label": "One", "path": "gallery/1.html"}]}, "J3 r2": {"open": [{"label": "Two", "path": "gallery/2.html"}]}})
        jobs = self.show()["jobs"]
        self.assertEqual([jobs[key]["open"][0]["label"] for key in ("J3", "J3 r2")], ["One", "Two"])
        self.assertTrue(self.press("open", "J3 r2", "Two")["ok"])
        self.assertTrue(self.press("open", "J3 r1", "One")["ok"])
        self.assertFalse(self.press("open", "J3 r2", id=jobs["J3"]["open"][0]["id"])["ok"])  # that page is another revision's
        self.assertEqual(self.called(), [["open", str(self.gallery / "2.html")], ["open", str(self.gallery / "1.html")]])

    def test_a_mistake_in_one_entry_is_named_and_the_others_still_work(self):
        self.put(self.gallery / "a.html")
        good = {"open": [{"label": "Page", "path": "gallery/a.html"}]}
        self.declare({"J1": good, "j2": good, "J3 r": good, "J4": [], "J5": {"open": "gallery/a.html"}, "J6": {"open": [{"label": "", "path": "gallery/a.html"}]},
                      "J7": {"opens": []}, "J8": {"launch": [{"label": "Go", "run": "gallery/a.html"}]}, "J9": {"kind": 3},
                      "J10": {"decided": "the person chose 2"}, "J11": {"decided": {"r1": " "}}, "J12": {"decided": {"first": "2"}}})
        said, bad = self.show(), ["j2", "J3 r", "J4", "J5", "J6", "J7", "J8", "J9", "J10", "J11", "J12"]
        self.assertEqual([b["label"] for b in said["jobs"]["J1"]["open"]], ["Page"])
        self.assertEqual(sorted(p.split(": ")[0] for p in said["problems"]), sorted(bad))
        self.assertFalse(set(bad) & set(said["jobs"]))
        self.assertIn("which revision", " ".join(p for p in said["problems"] if p.startswith("J10")))

    def test_a_file_that_cannot_be_used_is_refused_with_the_reason(self):
        for text, why in ((None, "is not there"), ("{", "is not JSON"), ("[]", "is not a dashboard file"), ('{"project": 3}', "project"),
                          (json.dumps({"project": "nettle", "places": {}, "jobs": {}}), "whole path"),
                          (json.dumps({"project": str(self.project), "places": {"gallery": "docs"}, "jobs": {}}), "whole path"),
                          (json.dumps({"project": str(self.project), "places": {}, "jobs": {}, "worktrees": "jobs"}), "jobs"),
                          (json.dumps({"project": str(self.project), "places": {}, "jobs": {}, "worktrees": ["jobs"]}), "worktrees"),
                          (json.dumps({"project": str(self.project), "places": {}, "jobs": {}, "extra": 1}), "extra")):
            with self.subTest(text):
                self.file.unlink(missing_ok=True)
                if text is not None:
                    self.file.write_text(text)
                said = self.ask("show")
                self.assertFalse(said["ok"])
                self.assertIn(why, said["why"])
                self.assertIn("nettle.json", said["why"])


class SubjectsTest(Base):
    """Which card a job is on, which project a card is in, and what older results are told as."""

    def test_subjects_views_and_what_is_told_are_passed_on(self):
        self.put(self.gallery / "nettle.html")
        self.declare({"J3": {"subject": "nettle ", "tell": {"r1": "decide · Approve the lamps", "r2": "history"}}, "J4": {"subject": "Panel"}},
                     views=[{"name": "Rally"}, {"name": "Tools"}],
                     subjects={"Nettle": {"about": "Small rally car", "also": ["Old Nettle"], "open": [{"label": "Gallery", "path": "gallery/nettle.html"}]},
                               "Panel": {"view": "Tools"}})
        said = self.show()
        self.assertEqual((said["problems"], said["views"]), ([], ["Rally", "Tools"]))
        nettle, panel = said["subjects"]["Nettle"], said["subjects"]["Panel"]
        self.assertEqual((nettle["about"], nettle["also"], nettle["view"], [link["label"] for link in nettle["open"]]),
                         ("Small rally car", ["Old Nettle"], "Rally", ["Gallery"]))
        self.assertEqual((panel["about"], panel["also"], panel["view"], panel["open"], panel["gone"]), (None, [], "Tools", [], []))
        self.assertEqual((said["jobs"]["J3"]["subject"], said["jobs"]["J3"]["tell"]), ("Nettle", {"r1": "decide · Approve the lamps", "r2": "history"}))
        self.assertEqual(said["jobs"]["J4"]["tell"], {})

    def test_a_file_from_before_there_were_subjects_still_works(self):
        self.declare({"J3": {"kind": "Car model"}})
        said = self.show()
        self.assertEqual((said["problems"], said["views"], said["subjects"], said["jobs"]["J3"]["subject"]), ([], ["nettle"], {}, None))

    def test_a_page_of_a_subject_is_opened_and_only_that_one(self):
        self.put(self.gallery / "nettle.html"), self.put(self.gallery / "a.html")
        self.declare({"J3": {"subject": "Nettle", "open": [{"label": "Page", "path": "gallery/a.html"}]}},
                     subjects={"Nettle": {"open": [{"label": "Gallery", "path": "gallery/nettle.html"}, {"label": "Gone", "path": "gallery/gone.html"}]}})
        said = self.show()
        link = said["subjects"]["Nettle"]["open"]
        self.assertEqual([one["label"] for one in link], ["Gallery"])
        self.assertIn("Gone: gallery/gone.html is not there", said["subjects"]["Nettle"]["gone"][0])
        self.assertTrue(self.ask("open", "--subject", "nettle", "--id", link[0]["id"])["ok"])
        self.assertEqual(self.called(), [["open", str(self.gallery / "nettle.html")]])
        for args in (("--subject", "Nettle", "--id", said["jobs"]["J3"]["open"][0]["id"]), ("--subject", "Gorse", "--id", link[0]["id"]),
                     ("--job", "J3", "--rev", "r1", "--id", link[0]["id"])):
            self.assertFalse(self.ask("open", *args)["ok"], args)
        self.assertEqual(len(self.called()), 1)

    def test_a_mistake_is_named_and_does_not_take_the_links_away(self):
        self.put(self.gallery / "a.html")
        page = {"open": [{"label": "Page", "path": "gallery/a.html"}]}
        self.declare({"J1": {**page, "subject": "Nettel"}, "J2": {**page, "tell": {"r1": "maybe"}}, "J3": {**page, "tell": "history"}, "J4": {**page, "tell": {"one": "history"}},
                      "J5 r1": {**page, "subject": "Nettle"}, "J6": {**page, "subject": 3}, "J7": {**page, "tell": {"r1": "decide · which"}, "subject": "Nettle"}},
                     subjects={"Nettle": {}, "Gorse": {"view": "Nowhere"}, "Kestrel": {"also": "Turbo"}, "Marlin": {"abuot": "x"}, " ": {}, "Orca": {"also": ["nettle"]}})
        said = self.show()
        problems = {p.split(": ")[0]: p for p in said["problems"]}
        self.assertEqual(sorted(problems), sorted(["J1", "J2", "J3", "J4", "J5 r1", "J6", "Gorse", "Kestrel", "Marlin", "“ ”", "Orca"]))
        self.assertIn("Nettel", problems["J1"])
        for key in ("J1", "J2", "J3", "J4", "J5 r1", "J6", "J7"):
            self.assertEqual([link["label"] for link in said["jobs"][key]["open"]], ["Page"], key)
            if key != "J7":
                self.assertEqual((said["jobs"][key]["subject"], said["jobs"][key]["tell"]), (None, {}), key)
        self.assertEqual(sorted(said["subjects"]), ["Gorse", "Kestrel", "Marlin", "Nettle", "Orca"])  # no reason to break a card up
        self.assertEqual((said["subjects"]["Gorse"]["view"], said["subjects"]["Orca"]["also"]), (said["views"][0], []))

    def test_views_that_make_no_sense_are_named_and_one_is_left(self):
        for views in ([], "Rally", [{"name": ""}], [{"name": "Rally"}, {"name": "rally"}], [{"title": "Rally"}], ["Rally"]):
            with self.subTest(views=views):
                self.declare({}, views=views)
                said = self.show()
                self.assertEqual((said["views"], [p.split(": ")[0] for p in said["problems"]]), (["nettle"], ["views"]))

    def test_a_view_may_name_a_file_of_its_own_and_a_mistake_in_that_costs_no_view(self):
        """For a project with a log of its own: subjects.py puts its cards there."""
        for first, second, wrong in (({}, {"file": "tools.json"}, 0), ({}, {"file": "/somewhere/tools.json"}, 0), ({}, {"file": 3}, 1), ({}, {"file": " "}, 1),
                                     ({}, {"file": self.file.name}, 1), ({"file": "tools.json"}, {}, 1)):
            with self.subTest(first=first, second=second):
                self.declare({}, views=[{"name": "Rally", **first}, {"name": "Tools", **second}])
                said = self.show()
                self.assertEqual((said["views"], [p.split(": ")[0] for p in said["problems"]]), (["Rally", "Tools"], ["views"] * wrong))


class OpenTest(Base):
    """A press opens exactly the one declared thing, or nothing."""

    def one(self, path: str, label: str = "It") -> dict:
        self.declare({"J3": {"open": [{"label": label, "path": path}]}})
        return self.show()["jobs"]["J3"]

    def refused(self, path: str, why: str) -> None:
        """Not offered, and not opened for somebody who asks for it all the same."""
        job = self.one(path)
        self.assertEqual(job["open"], [], path)
        self.assertIn(why, job["gone"][0])
        id = hashlib.sha256(json.dumps({"label": "It", "path": path}, sort_keys=True).encode()).hexdigest()[:12]
        said = self.press("open", "J3 r1", id=id)
        self.assertFalse(said["ok"], path)
        self.assertIn(why, said["why"])
        self.assertEqual(self.called(), [])

    def test_a_page_is_opened_by_its_own_path_whatever_its_name(self):
        name = "a b'\"$(touch x);--vs-é.html"
        page = self.put(self.gallery / name)
        self.one(f"gallery/{name}")
        self.assertEqual(self.press("open", "J3 r1", "It"), {"ok": True})
        self.assertEqual(self.called(), [["open", str(page)]])
        self.assertFalse((self.root / "x").exists())

    def test_nothing_outside_the_named_places_is_offered_or_opened(self):
        self.put(self.root / "secret.html"), self.put(self.root / "gallery-2/a.html")
        (self.gallery / "link.html").symlink_to(self.root / "secret.html")
        (self.gallery / "way-out").symlink_to(self.root)
        for path in ("gallery/../secret.html", "gallery//" + str(self.root / "secret.html"), "gallery/link.html", "gallery/way-out/secret.html",
                     "gallery/../gallery-2/a.html"):
            with self.subTest(path):
                self.refused(path, "outside")
        for path in ("elsewhere/a.html", str(self.root / "secret.html"), "secret.html", "https://example.invalid/a.html"):
            with self.subTest(path):
                self.refused(path, "not one of the places")

    def test_what_would_run_is_never_opened(self):
        for name in ("go.command", "go.sh", "go.terminal", "go.scpt", "go.webloc", "go.url", "go.fileloc", "go.py", "go", "go.html.app", "go.dmg", "go.pkg", "go.jar", "go.HTA"):
            with self.subTest(name):
                self.put(self.gallery / name)
                self.refused(f"gallery/{name}", "only shown in Finder")
        for name in ("Game.app", "flow.workflow", "plain"):
            with self.subTest(name):
                self.put(self.gallery / name / "Contents/Info.plist")
                self.refused(f"gallery/{name}", "only shown in Finder")

    def test_a_folder_is_opened_as_a_folder(self):
        (self.gallery / "0.13.0-rc1").mkdir()
        self.one("gallery/0.13.0-rc1")
        self.assertTrue(self.press("open", "J3 r1", "It")["ok"])
        self.assertEqual(self.called(), [["open", str(self.gallery / "0.13.0-rc1")]])

    def test_a_written_report_is_read_in_a_tab_and_never_handed_to_whatever_app_has_claimed_markdown(self):
        report = self.put(self.jobs / "j3-lamps/docs/report.md", "# Lamps\n")
        self.one("jobs/j3-lamps/docs/report.md", "Report")
        said = self.press("open", "J3 r1", "Report")
        self.assertEqual(said, {"ok": True, "tab": {"name": "J3 Report", "folder": str(report.parent), "argv": ["glow", "-p", str(report)]}})
        (self.bin / "glow").unlink()
        self.assertEqual(self.press("open", "J3 r1", "Report")["tab"]["argv"], ["less", str(report)])
        self.put(self.jobs / "j3-lamps/docs/notes.txt")
        self.one("jobs/j3-lamps/docs/notes.txt", "Notes")
        self.assertEqual(self.press("open", "J3 r1", "Notes")["tab"]["argv"][0], "less")
        self.assertEqual(self.called(), [])

    def test_a_link_that_changed_since_it_was_shown_opens_nothing(self):
        self.put(self.gallery / "a.html"), self.put(self.gallery / "b.html")
        shown = self.one("gallery/a.html")["open"][0]["id"]
        self.one("gallery/b.html")  # the same words on the button, for another page
        said = self.press("open", "J3 r1", id=shown)
        self.assertFalse(said["ok"])
        self.assertIn("changed since", said["why"])
        self.assertEqual(self.called(), [])

    def test_a_page_that_is_gone_by_the_time_of_the_press_is_said_to_be_gone(self):
        page = self.put(self.gallery / "a.html")
        shown = self.one("gallery/a.html")["open"][0]["id"]
        page.unlink()
        self.assertIn("is not there", self.press("open", "J3 r1", id=shown)["why"])
        self.assertEqual(self.called(), [])

    def test_when_the_computer_cannot_open_it_its_own_words_are_passed_on(self):
        self.put(self.gallery / "a.html")
        self.one("gallery/a.html")
        self.put(Path(f"{self.calls}.fail"))
        said = self.press("open", "J3 r1", "It")
        self.assertFalse(said["ok"])
        self.assertIn("no application knows how to open it", said["why"])

    def test_only_a_job_a_revision_and_a_button_can_be_named(self):
        self.put(self.gallery / "a.html")
        id = self.one("gallery/a.html")["open"][0]["id"]
        for job, rev, button in (("J3 r1", "r1", id), ("../J3", "r1", id), ("J3\n", "r1", id), ("J٣", "r1", id), ("J3", "r1; open x", id), ("J3", "r1", "gallery/a.html"), ("J3", "r1", "")):
            done = self.run_helper("open", "--job", job, "--rev", rev, "--id", button)
            self.assertNotEqual(done.returncode, 0, (job, rev, button))
        self.assertEqual(self.called(), [])


class RevealTest(Base):
    def test_a_declared_file_is_shown_in_its_folder_and_a_declared_folder_is_opened(self):
        sheet = self.put(self.jobs / "j3-lamps/docs/pictures/sheet.png")
        self.declare({"J3": {"reveal": "jobs/j3-lamps/docs/pictures/sheet.png"}, "J4": {"reveal": "jobs/j3-lamps/docs/pictures"}})
        self.assertEqual([self.press("reveal", key) for key in ("J3 r1", "J4 r2")], [{"ok": True}] * 2)
        self.assertEqual(self.called(), [["open", "-R", str(sheet)], ["open", str(sheet.parent)]])

    def test_what_would_run_is_shown_and_not_started(self):
        self.put(self.gallery / "Game.app/Contents/Info.plist"), self.put(self.gallery / "go.command")
        self.declare({"J3": {"reveal": "gallery/Game.app"}, "J4": {"reveal": "gallery/go.command"}})
        self.press("reveal", "J3 r1"), self.press("reveal", "J4 r1")
        self.assertEqual(self.called(), [["open", "-R", str(self.gallery / "Game.app")], ["open", "-R", str(self.gallery / "go.command")]])

    def test_without_one_declared_it_is_the_jobs_worktree_and_else_the_first_link(self):
        page = self.put(self.gallery / "a.html")
        self.declare({"J3": {"open": [{"label": "Page", "path": "gallery/a.html"}]}})
        self.press("reveal", "J3 r1")
        (self.jobs / "j3-lamps").mkdir()
        self.press("reveal", "J3 r1")
        self.assertEqual(self.called(), [["open", "-R", str(page)], ["open", str(self.jobs / "j3-lamps")]])

    def test_with_nothing_to_show_it_says_so(self):
        self.declare({})
        self.assertIn("Nothing", self.press("reveal", "J3 r1")["why"])
        self.assertEqual(self.called(), [])


class LaunchTest(Base):
    """A launcher starts only as it was reviewed: this script, these words after it, this commit, nothing changed beside it."""

    def setUp(self):
        super().setUp()
        self.tree = self.jobs / "j3-lamps"
        self.script = self.put(self.tree / "art/try.sh", '#!/bin/sh\nprintf "%s|" "$PWD" "$@" > "$CALLS"\necho the game would open now\n')
        self.script.chmod(0o755)
        self.put(self.tree / "game/main.gd", "one\n"), self.put(self.tree / "docs/plan.md", "one\n")
        for words in (["init", "-b", "main"], ["add", "."], ["commit", "-m", "start"]):
            self.git(*words)
        self.reviewed = self.entry()
        self.declare({"J3": {"launch": [self.reviewed]}})

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=self.tree, env=self.env,
                              check=True, capture_output=True, timeout=30, text=True).stdout.strip()

    def entry(self, **more) -> dict:
        return {"label": "Drive it", "run": "jobs/j3-lamps/art/try.sh", "with": ["stock", "--stage", "7 or 8"], "uses": ["art", "game"],
                "commit": self.git("rev-parse", "HEAD"), "sha256": hashlib.sha256(self.script.read_bytes()).hexdigest(), **more}

    def id(self) -> str:
        return hashlib.sha256(json.dumps(self.reviewed, sort_keys=True).encode()).hexdigest()[:12]

    def held(self, why: str) -> None:
        """Not offered, with the reason, and refused at the press and once more in the tab."""
        job = self.show()["jobs"]["J3"]
        self.assertEqual(job["launch"], [])
        self.assertIn("Drive it: ", job["gone"][0])
        self.assertIn(why, job["gone"][0])
        said = self.press("launch", "J3 r1", id=self.id())
        self.assertFalse(said["ok"])
        self.assertIn(why, said["why"])
        done = self.run_helper("run", "--job", "J3", "--rev", "r1", "--id", self.id())
        self.assertEqual((done.returncode, done.stdout), (1, b""))
        self.assertIn(why, done.stderr.decode())
        self.assertFalse(self.calls.exists())
        self.assertEqual(job["reveal"], "j3-lamps")  # and its folder can still be shown

    def test_a_press_starts_nothing_by_itself_and_names_the_tab_that_does(self):
        said = self.press("launch", "J3 r1", "Drive it")
        self.assertEqual((said["ok"], said["tab"]["name"], said["tab"]["folder"]), (True, "J3 Drive it", str(self.tree)))
        self.assertFalse(self.calls.exists())
        done = subprocess.run(said["tab"]["argv"], cwd=self.root, env=self.env, capture_output=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(self.calls.read_text().split("|")[:-1], [str(self.tree), "stock", "--stage", "7 or 8"])
        self.assertIn(b"the game would open now", done.stdout)
        self.assertIn(b"J3 r1", done.stdout)

    def test_a_script_that_changed_since_it_was_reviewed_is_not_started(self):
        self.script.write_text("#!/bin/sh\necho something else\n")
        self.held("changed since it was reviewed")

    def test_the_script_itself_counts_also_where_it_is_not_among_what_it_uses(self):
        self.reviewed = self.entry(uses=["game"])
        self.declare({"J3": {"launch": [self.reviewed]}})
        self.assertTrue(self.press("launch", "J3 r1", "Drive it")["ok"])
        self.script.write_text("#!/bin/sh\necho something else\n")
        self.held("try.sh changed since it was reviewed")

    def test_another_commit_than_the_reviewed_one_is_not_started(self):
        self.put(self.tree / "game/main.gd", "two\n")
        self.git("commit", "-am", "more")
        self.held("another commit")

    def test_a_changed_or_an_added_file_among_those_it_uses_holds_it(self):
        self.put(self.tree / "game/main.gd", "two\n")
        self.held("changed since it was reviewed")
        self.put(self.tree / "game/main.gd", "one\n")
        self.assertTrue(self.press("launch", "J3 r1", "Drive it")["ok"])
        self.put(self.tree / "game/added.gd")
        self.held("changed since it was reviewed")

    def test_a_change_it_does_not_use_is_no_matter(self):
        self.put(self.tree / "docs/plan.md", "two\n"), self.put(self.tree / "handoff.md")
        self.assertTrue(self.press("launch", "J3 r1", "Drive it")["ok"])

    def test_when_nothing_says_what_it_uses_everything_counts(self):
        self.reviewed = {key: value for key, value in self.entry().items() if key != "uses"}
        self.declare({"J3": {"launch": [self.reviewed]}})
        self.assertTrue(self.press("launch", "J3 r1", "Drive it")["ok"])
        self.put(self.tree / "handoff.md")
        self.held("changed since it was reviewed")

    def test_a_script_that_may_not_be_started_or_is_in_no_repository_is_not(self):
        self.script.chmod(0o644)
        self.held("may not be started")
        self.script.chmod(0o755)
        shutil.rmtree(self.tree / ".git")
        self.held("no commit")

    def test_a_script_outside_the_named_places_is_not_started(self):
        shutil.copy(self.script, self.root / "try.sh")
        self.reviewed = self.entry(run="jobs/../try.sh")
        self.declare({"J3": {"launch": [self.reviewed]}})
        self.held("outside")

    def test_every_part_of_the_review_has_to_be_written_down(self):
        for part in ("label", "run", "commit", "sha256"):
            with self.subTest(part):
                self.declare({"J3": {"launch": [{key: value for key, value in self.entry().items() if key != part}]}})
                self.assertTrue(self.show()["problems"][0].startswith("J3: "))
                self.assertFalse(self.press("launch", "J3 r1", id=self.id())["ok"])
        self.assertFalse(self.calls.exists())

    def test_a_launcher_is_not_opened_and_a_link_is_not_launched(self):
        self.put(self.gallery / "a.html")
        self.declare({"J3": {"launch": [self.reviewed], "open": [{"label": "Page", "path": "gallery/a.html"}]}})
        page = self.show()["jobs"]["J3"]["open"][0]["id"]
        self.assertFalse(self.press("open", "J3 r1", id=self.id())["ok"])
        self.assertFalse(self.press("launch", "J3 r1", id=page)["ok"])
        self.assertFalse(self.calls.exists())

    def test_looking_leaves_the_repository_as_it_was(self):
        """A worker may be busy in there: no lock is taken and git's own list of files is not written again."""
        index = self.tree / ".git/index"
        os.utime(self.tree / "game/main.gd", (1, 1))  # git would like to note that down
        before = index.read_bytes(), index.stat().st_mtime_ns
        self.press("launch", "J3 r1", "Drive it")
        self.assertEqual((index.read_bytes(), index.stat().st_mtime_ns), before)

    def test_a_git_environment_left_over_from_another_repository_does_not_lead_elsewhere(self):
        self.env["GIT_DIR"] = str(self.root / "elsewhere")
        self.assertTrue(self.press("launch", "J3 r1", "Drive it")["ok"])


if __name__ == "__main__":
    unittest.main()
