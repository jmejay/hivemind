"""Tests for the files that a skill brings with it. Stdlib only, offline, in throwaway folders and homes."""
from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from test_hivemind import SRC, Base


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
            if skill.name != "probe":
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


if __name__ == "__main__":
    unittest.main()
