"""Tests for the gamedev-agent worker system. Stdlib only, offline.

Everything runs in a throwaway home. The hc tests use a private hc session of
their own (never the user's core) and stop it afterwards. No real agent is
started: the wrappers are fake zsh functions that write down their arguments.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
JME = SRC / "profiles" / "jme.conf"
ROLES = ["environment-artist", "game-designer", "gameplay-engineer", "release-manager",
         "simulation-engineer", "vehicle-artist", "visual-reviewer"]
ASTRA = "codexjj --approve-for-me --no-daemon --model gpt-6.3-astra -c model_reasoning_effort=high"
FABLE_HIGH = "claudejj --model fable --effort high --permission-mode auto"
FABLE_MAX = "claudejj --model fable --effort max --permission-mode auto"
EXPECTED = {
    "vehicle-artist": ASTRA, "environment-artist": ASTRA, "visual-reviewer": ASTRA,
    "gameplay-engineer": FABLE_HIGH, "release-manager": FABLE_HIGH,
    "simulation-engineer": FABLE_MAX, "game-designer": FABLE_MAX,
}
FAKE_ZSHRC = """\
codexjj() { print -r -- "codexjj|$PWD|$*" >> "$HOME/launch.log" }
claudejj() { print -r -- "claudejj|$PWD|$*" >> "$HOME/launch.log" }
"""
OTHER_USER = """\
[launcher:mine]
wrapper = my-claude
args = --model some-model --permission-mode manual

[roles]
""" + "".join(f"{role} = mine\n" for role in ROLES)


class Sandbox:
    """A throwaway home with a fake zsh startup file and bare agent binaries that must never run."""

    def __init__(self, zshrc: str = FAKE_ZSHRC, path: str | None = None):
        self.root = Path(os.path.realpath(tempfile.mkdtemp(prefix="gd")))
        self.home = self.root / "home"
        self.work = self.root / "work"
        shims = self.root / "shims"
        for folder in (self.home, self.work, shims, self.root / "tmp"):
            folder.mkdir()
        (self.home / ".zshrc").write_text(zshrc)
        for bare in ("codex", "claude"):
            shim = shims / bare
            shim.write_text('#!/bin/sh\necho ran > "$HOME/BARE-RAN"\n')
            shim.chmod(0o755)
        self.shims = shims
        self.env = {"HOME": str(self.home), "TMPDIR": str(self.root / "tmp"),
                    "PYTHONDONTWRITEBYTECODE": "1",  # Apple's python3 caches bytecode under HOME
                    "PATH": f"{shims}:{path or '/usr/bin:/bin'}"}
        self.templates = self.home / ".config" / "herdr-core" / "templates"
        self.data = self.home / ".local" / "share" / "gamedev-agent"

    def install(self, *args: str, src: Path = SRC) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(src / "install.py"), *args], cwd=src,
                              env=self.env, capture_output=True, text=True, timeout=120)

    def files(self) -> dict[str, bytes]:
        return {str(p.relative_to(self.home)): p.read_bytes()
                for p in sorted(self.home.rglob("*")) if p.is_file()}

    def command(self, role: str) -> str:
        for line in (self.templates / f"{role}.md").read_text().splitlines():
            if line.startswith("command:"):
                return line.partition(":")[2].strip()
        raise AssertionError(f"{role} has no command")

    def launch(self, role: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        """Run the template's command the way hc does: through sh."""
        return subprocess.run(["sh", "-c", self.command(role)], cwd=cwd or self.work, env=self.env,
                              capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)

    def log(self) -> list[str]:
        log = self.home / "launch.log"
        return log.read_text().splitlines() if log.exists() else []

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


class Base(unittest.TestCase):
    zshrc = FAKE_ZSHRC

    def setUp(self):
        self.box = Sandbox(self.zshrc)
        self.addCleanup(self.box.close)

    def installed(self, *extra: str) -> subprocess.CompletedProcess:
        done = self.box.install("install", "--profile", str(JME), *extra)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done


class InstallTest(Base):
    def test_dry_run_writes_nothing(self):
        before = self.box.files()
        done = self.installed("--dry-run")
        self.assertIn("would create", done.stdout)
        self.assertEqual(self.box.files(), before)

    def test_writes_seven_templates_and_stays_in_its_two_folders(self):
        self.installed()
        self.assertEqual(sorted(p.stem for p in self.box.templates.glob("*.md")), ROLES)
        for name in self.box.files():
            self.assertTrue(name == ".zshrc" or name.startswith(".config/herdr-core/templates/")
                            or name.startswith(".local/share/gamedev-agent/"), name)

    def test_each_role_starts_with_its_personal_wrapper_model_and_options(self):
        self.installed()
        launch = shlex.quote(str(self.box.data / "bin" / "launch"))
        for role, expected in EXPECTED.items():
            self.assertEqual(self.box.command(role), f"{launch} {expected}", role)

    def test_templates_name_real_absolute_paths(self):
        self.installed()
        self.assertTrue(os.access(self.box.data / "bin" / "launch", os.X_OK))
        for role in ROLES:
            text = (self.box.templates / f"{role}.md").read_text()
            self.assertIn("managed_by: gamedev-agent", text)
            for path in re.findall(r"`(/[^`]+\.md)`", text):
                self.assertTrue(Path(path).is_file(), f"{role}: {path}")
        text = (self.box.templates / "vehicle-artist.md").read_text()
        for needed in ("skills/reference-match/SKILL.md", "skills/handoff/SKILL.md",
                       "lessons/vehicle-art.md", "lessons/all.md", "Protect QA files",
                       "Match the camera before the geometry", "hc send"):
            self.assertIn(needed, text)

    def test_every_worker_reports_by_hc_waits_and_does_not_close_itself(self):
        self.installed()
        for role in ROLES:
            text = (self.box.templates / f"{role}.md").read_text()
            self.assertIn("hc send <root>", text, role)
            self.assertIn("There is no inbox", text, role)
            self.assertIn("Do not close your terminal", text, role)

    def test_visual_reviewer_is_blind(self):
        self.installed()
        text = (self.box.templates / "visual-reviewer.md").read_text()
        self.assertNotIn("/skills/", text)
        self.assertNotIn("/lessons/", text)
        self.assertIn("Open only those images", text)
        self.assertIn("not blind", text)

    def test_install_twice_changes_nothing(self):
        self.installed()
        before = self.box.files()
        self.assertIn("(0 changed)", self.installed().stdout)
        self.assertEqual(self.box.files(), before)

    def test_refuses_to_overwrite_a_template_it_did_not_write(self):
        self.box.templates.mkdir(parents=True)
        (self.box.templates / "vehicle-artist.md").write_text("mine\n")
        before = self.box.files()
        done = self.box.install("install", "--profile", str(JME))
        self.assertEqual(done.returncode, 1)
        self.assertIn("conflict", done.stderr)
        self.assertEqual(self.box.files(), before)

    def test_refuses_to_overwrite_an_installed_file_edited_by_hand(self):
        self.installed()
        edited = self.box.data / "lessons" / "all.md"
        edited.write_text("my own note\n")
        done = self.box.install("install", "--profile", str(JME))
        self.assertEqual(done.returncode, 1)
        self.assertEqual(edited.read_text(), "my own note\n")

    def test_unrelated_files_survive_install_and_uninstall(self):
        self.box.templates.mkdir(parents=True)
        (self.box.templates / "reviewer.md").write_text("---\ncommand: pi\n---\nReview.\n")
        (self.box.templates.parent / "config.toml").write_text("notes = false\n")
        before = self.box.files()
        self.installed()
        self.assertEqual(self.box.install("uninstall").returncode, 0)
        self.assertEqual(self.box.files(), before)

    def test_uninstall_removes_all_it_made_and_its_empty_folders(self):
        self.installed()
        self.assertIn("would remove", self.box.install("uninstall", "--dry-run").stdout)
        self.assertTrue(self.box.data.is_dir())
        self.assertEqual(self.box.install("uninstall").returncode, 0)
        self.assertEqual(list(self.box.files()), [".zshrc"])
        self.assertFalse(self.box.data.exists())
        self.assertFalse(self.box.templates.parent.exists())
        self.assertIn("nothing is installed", self.box.install("uninstall").stdout)

    def test_uninstall_leaves_a_file_edited_by_hand(self):
        self.installed()
        edited = self.box.templates / "game-designer.md"
        edited.write_text("mine now\n")
        done = self.box.install("uninstall")
        self.assertIn("left in place", done.stdout)
        self.assertEqual(edited.read_text(), "mine now\n")
        self.assertEqual(sorted(self.box.files()), [".config/herdr-core/templates/game-designer.md", ".zshrc"])

    def test_a_role_dropped_from_the_source_is_removed_on_reinstall(self):
        copy = self.box.root / "src"
        shutil.copytree(SRC, copy)
        (copy / "roles" / "extra-role.md").write_text(
            "---\ndescription: extra\nprotocol: worker\nskills: handoff\nlessons: all\n---\nYou are extra.\n")
        profile = copy / "profiles" / "jme.conf"
        profile.write_text(profile.read_text() + "extra-role = fable-high\n")
        self.assertEqual(self.box.install("install", "--profile", str(profile), src=copy).returncode, 0)
        self.assertTrue((self.box.templates / "extra-role.md").is_file())
        self.installed()
        self.assertFalse((self.box.templates / "extra-role.md").exists())

    def test_there_is_no_default_profile(self):
        done = self.box.install("install")
        self.assertEqual(done.returncode, 2)
        self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_a_role_without_a_launcher_stops_the_install(self):
        for broken in (OTHER_USER.replace("vehicle-artist = mine\n", ""),
                       OTHER_USER.replace("game-designer = mine", "game-designer = nowhere"),
                       OTHER_USER + "no-such-role = mine\n"):
            profile = self.box.root / "broken.conf"
            profile.write_text(broken)
            done = self.box.install("install", "--profile", str(profile))
            self.assertEqual(done.returncode, 1, broken)
            self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_xdg_folders_are_honoured(self):
        self.box.env.update(XDG_CONFIG_HOME=str(self.box.root / "cfg"), XDG_DATA_HOME=str(self.box.root / "dat"))
        self.installed()
        self.assertTrue((self.box.root / "cfg" / "herdr-core" / "templates" / "vehicle-artist.md").is_file())
        self.assertTrue((self.box.root / "dat" / "gamedev-agent" / "bin" / "launch").is_file())
        self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_verify_and_snippet(self):
        self.assertEqual(self.box.install("verify", "--skip-hc").returncode, 1)  # not installed
        self.installed()
        done = self.box.install("verify", "--skip-hc")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("ok: codexjj is a function", done.stdout)
        snippet = self.box.install("snippet").stdout
        self.assertIn(str(self.box.data / "agent.md"), snippet)
        for needed in ("project-only", "shared", "no change", "run log"):
            self.assertIn(needed, snippet)
        manifest = json.loads((self.box.data / "manifest.json").read_text())
        self.assertEqual((manifest["source"], manifest["profile"]), (str(SRC), str(JME)))
        self.assertIn("source_commit", manifest)
        self.assertIn("source_remote", manifest)
        (self.box.data / "bin" / "launch").write_text("#!/bin/sh\n")
        self.assertIn("changed since install", self.box.install("verify", "--skip-hc").stderr)

    def test_the_folder_holds_no_personal_paths(self):
        for path in SRC.rglob("*"):
            if path.is_file() and path != JME and not {".git", "__pycache__", "tests"} & set(path.relative_to(SRC).parts):
                text = path.read_text()
                for personal in ("/Users/", "~/personal", "~/Duel", ".claude-jj", ".codex-jj"):
                    self.assertNotIn(personal, text, path)


class OtherUserTest(Base):
    zshrc = 'my-claude() { print -r -- "my-claude|$PWD|$*" >> "$HOME/launch.log" }\n'

    def setUp(self):
        super().setUp()
        self.profile = self.box.root / "me.conf"
        self.profile.write_text(OTHER_USER)

    def test_another_users_wrappers_and_models_replace_jamies_everywhere(self):
        self.assertEqual(self.box.install("install", "--profile", str(self.profile)).returncode, 0)
        for name, content in self.box.files().items():
            if "/templates/" in name or name.endswith(("profile.conf", "forbid-cwd")):
                self.assertNotIn(b"codexjj", content, name)
                self.assertNotIn(b"claudejj", content, name)
        self.assertFalse((self.box.data / "forbid-cwd").exists())
        self.assertEqual(self.box.install("verify", "--skip-hc").returncode, 0)
        self.assertEqual(self.box.launch("release-manager").returncode, 0)
        self.assertEqual(self.box.log(), [f"my-claude|{self.box.work}|--model some-model --permission-mode manual"])

    def test_verify_names_a_wrapper_that_is_not_defined(self):
        self.assertEqual(self.box.install("install", "--profile", str(JME)).returncode, 0)
        done = self.box.install("verify", "--skip-hc")
        self.assertEqual(done.returncode, 1)
        self.assertIn("codexjj is not a function", done.stderr)
        self.assertIn("claudejj is not a function", done.stderr)


class LaunchTest(Base):
    def test_mocked_launch_of_every_role_from_another_folder(self):
        self.installed()
        for role in ROLES:
            done = self.box.launch(role)
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.box.log(), [EXPECTED[r].replace(" ", f"|{self.box.work}|", 1) for r in ROLES])
        self.assertFalse((self.box.home / "BARE-RAN").exists())

    def test_forbidden_folder_is_refused(self):
        self.installed()
        work = self.box.home / "Duel" / "project"
        work.mkdir(parents=True)
        done = self.box.launch("gameplay-engineer", cwd=work)
        self.assertEqual(done.returncode, 78)
        self.assertIn("refusing to start claudejj", done.stderr)
        self.assertEqual(self.box.log(), [])

    def test_bad_wrapper_name_is_refused(self):
        self.installed()
        done = subprocess.run([str(self.box.data / "bin" / "launch"), "claudejj; claude"], env=self.box.env,
                              capture_output=True, text=True, cwd=self.box.work)
        self.assertEqual(done.returncode, 64)
        self.assertFalse((self.box.home / "BARE-RAN").exists())


class FailClosedTest(Base):
    zshrc = "# no wrappers here\n"

    def test_missing_function_starts_nothing_and_never_runs_the_bare_binary(self):
        self.installed()
        for role in ("vehicle-artist", "game-designer"):
            done = self.box.launch(role)
            self.assertEqual(done.returncode, 127, role)
            self.assertIn("is not a function", done.stderr)
        self.assertEqual(self.box.log(), [])
        self.assertFalse((self.box.home / "BARE-RAN").exists())

    def test_a_program_with_the_wrappers_name_is_not_a_function(self):
        self.installed()
        fake = self.box.shims / "codexjj"
        fake.write_text('#!/bin/sh\necho ran > "$HOME/BARE-RAN"\n')
        fake.chmod(0o755)
        self.assertEqual(self.box.launch("vehicle-artist").returncode, 127)
        self.assertFalse((self.box.home / "BARE-RAN").exists())


class AdaptationTest(Base):
    def test_the_guides_non_game_role_installs(self):
        copy = self.box.root / "src"
        shutil.copytree(SRC, copy)
        guide = (copy / "agent.md").read_text()
        self.assertIn("cp roles/gameplay-engineer.md roles/web-engineer.md", guide)
        self.assertIn("web-engineer = fable-high", guide)
        shutil.copy(copy / "roles" / "gameplay-engineer.md", copy / "roles" / "web-engineer.md")
        profile = copy / "profiles" / "jme.conf"
        profile.write_text(profile.read_text() + "web-engineer = fable-high\n")
        done = self.box.install("install", "--profile", "profiles/jme.conf", src=copy)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(self.box.command("web-engineer").endswith(FABLE_HIGH))


def fenced(language: str) -> list[str]:
    """The lines of every ```<language> block in the guide."""
    lines, inside = [], False
    for line in (SRC / "agent.md").read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            inside = stripped == f"```{language}" if not inside else False
        elif inside and stripped:
            lines.append(stripped)
    return lines


class GuideTest(unittest.TestCase):
    def test_every_hc_run_in_the_guide_is_a_safe_named_dispatch(self):
        runs = [l for l in fenced("sh") if l.startswith("hc run")]
        self.assertGreaterEqual(len(runs), 3)
        for line in runs:
            words = shlex.split(line)
            self.assertIn("--bg", words, line)
            self.assertRegex(words[words.index("--name") + 1], r"^[a-z0-9_-]{1,32}$")
            self.assertTrue(words[words.index("--cwd") + 1].startswith("/"), line)
            self.assertIn(words[-2], ROLES + ["web-engineer"], line)
            self.assertIn("hc send $HC_TERMINAL_ID", words[-1], line)
            self.assertIn(f'{words[-2]} "', line)  # double quotes, so the root's address is filled in

    def test_the_guide_covers_what_a_root_needs(self):
        guide = (SRC / "agent.md").read_text()
        for needed in ("## 3. Quickstart", "## 6. Starting a root", "AGENTS.md", "CLAUDE.md", "No inbox",
                       "20 minutes", "--outlive-parent", "visual-reviewer", "There are no fallbacks",
                       "hc kill", "Never remove a worktree with `--force`", "## 9. A project that is not a game",
                       "**Project-only.**", "**Shared.**", "**No change.**", "`source_remote`"):
            self.assertIn(needed, guide)

    def test_root_readme_shows_the_roles_and_only_commands_the_guide_has(self):
        readme = SRC.parent / "README.md"
        if not (SRC.parent / "agent.md").is_file():
            self.skipTest("this folder is on its own, outside the agent repo")
        text = readme.read_text()
        for needed in ROLES + ["](agent.md)", "](gamedev-agent/agent.md)", "0 fault(s)", "profiles/jme.conf"]:
            self.assertIn(needed, text)
        tested = set(fenced("sh")) | {"python3 install.py snippet"}  # snippet: test_verify_and_snippet
        commands = [l.strip() for l in text.splitlines() if l.strip().startswith("python3 install.py")]
        self.assertGreaterEqual(len(commands), 4)
        for command in commands:
            self.assertIn(command, tested)

    def test_root_agent_md_points_here_without_repeating_it(self):
        root = SRC.parent / "agent.md"
        if not root.is_file():
            self.skipTest("this folder is on its own, outside the agent repo")
        text = root.read_text()
        self.assertIn("gamedev-agent/agent.md", text)
        self.assertLess(len(text.splitlines()), 40)


@unittest.skipUnless(shutil.which("hc") and shutil.which("zsh"), "hc and zsh are needed")
class HcTest(unittest.TestCase):
    """The real hc, in a private session with its own folders. Never the user's core."""

    @classmethod
    def setUpClass(cls):
        cls.box = Sandbox(path=os.environ["PATH"])
        run_dir = cls.box.root / "r"
        if len(str(run_dir)) > 60:  # a unix socket path has to stay short
            run_dir = Path(tempfile.mkdtemp(prefix="gd", dir="/tmp"))
        cls.run_dir = run_dir
        cls.box.env.update(
            XDG_CONFIG_HOME=str(cls.box.home / ".config"), XDG_DATA_HOME=str(cls.box.home / ".local" / "share"),
            XDG_STATE_HOME=str(cls.box.root / "state"), XDG_RUNTIME_DIR=str(run_dir),
            HC_SESSION=f"gdt{os.getpid()}")
        done = cls.box.install("install", "--profile", str(JME))
        assert done.returncode == 0, done.stderr

    @classmethod
    def tearDownClass(cls):
        cls.hc("server", "stop")
        cls.box.close()
        shutil.rmtree(cls.run_dir, ignore_errors=True)

    @classmethod
    def hc(cls, *args: str) -> subprocess.CompletedProcess:
        env = cls.box.env
        assert env["HC_SESSION"].startswith("gdt") and not any(k.startswith("HC_T") for k in env)
        return subprocess.run(["hc", *args], env=env, capture_output=True, text=True, timeout=120,
                              stdin=subprocess.DEVNULL)

    def test_hc_itself_lists_the_seven_roles_with_their_commands(self):
        listed = {t["name"]: t for t in json.loads(self.hc("templates", "--json").stdout)["templates"]}
        for role, expected in EXPECTED.items():
            self.assertIn(role, listed)
            self.assertTrue(listed[role]["command"].endswith(expected), role)
            self.assertTrue(listed[role]["description"], role)

    def test_guide_install_commands_run_as_written(self):
        commands = [l for l in fenced("sh") if "python3 install.py" in l]
        self.assertEqual([c.split("install.py ")[1].split()[0] for c in commands],
                         ["install", "install", "verify", "install"])
        before = self.box.files()
        for command in commands:
            done = subprocess.run(["sh", "-c", command], cwd=SRC, env=self.box.env, capture_output=True,
                                  text=True, timeout=180, stdin=subprocess.DEVNULL)
            self.assertEqual(done.returncode, 0, f"{command}\n{done.stdout}\n{done.stderr}")
            if command.startswith("python3 install.py verify"):
                self.assertIn("0 fault(s)", done.stdout)
                self.assertIn("ok: hc lists visual-reviewer", done.stdout)
            if command.startswith("env "):  # the throwaway-home trial must leave this home alone
                trial = Path(re.search(r"templates in (\S+)/\.config/herdr-core/templates", done.stdout).group(1))
                self.addCleanup(shutil.rmtree, trial, ignore_errors=True)
                self.assertTrue(trial.name.startswith("tmp."), trial)  # mktemp's own folder
                self.assertNotIn(str(self.box.home), done.stdout)
        self.assertEqual(self.box.files(), before)

    def test_guide_hc_commands_use_options_hc_has(self):
        for line in [l for l in fenced("sh") if l.startswith("hc ")]:
            words = shlex.split(line)
            usage = self.hc(words[1], "--help").stdout
            self.assertIn("Usage: hc " + words[1], usage, line)
            for word in words[2:]:
                if word.startswith("--"):
                    self.assertIn(word, usage, line)

    def test_mocked_launch_through_hc_in_a_project_folder(self):
        # First prove that this private core gives its terminals the throwaway home.
        guard = self.box.templates / "gd-guard.md"
        guard.write_text("---\ncommand: echo GUARD=$HOME\n---\nguard\n")
        self.addCleanup(guard.unlink)
        self.hc("run", "--bg", "--no-parent", "--name", "gd-guard", "--cwd", str(self.box.work), "gd-guard")
        self.hc("wait", "gd-guard", "--timeout", "30")
        self.assertIn(f"GUARD={self.box.home}", self.hc("read", "gd-guard").stdout)
        for name, role in (("j1-car", "vehicle-artist"), ("j2-sim", "simulation-engineer")):
            done = self.hc("run", "--bg", "--no-parent", "--name", name, "--label", "job=J1",
                           "--cwd", str(self.box.work), role, "J1. Mock task. Report with hc send t0.")
            started = json.loads(done.stdout)
            self.assertEqual((started["name"], started["template"]), (name, role), done.stderr)
            self.assertEqual(json.loads(self.hc("wait", name, "--timeout", "30").stdout)["exit_code"], 0)
        self.assertEqual(self.box.log(), [f"codexjj|{self.box.work}|{ASTRA.split(' ', 1)[1]}",
                                          f"claudejj|{self.box.work}|{FABLE_MAX.split(' ', 1)[1]}"])


if __name__ == "__main__":
    unittest.main()
