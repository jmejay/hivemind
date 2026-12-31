"""Tests for the hivemind worker system. Stdlib only, offline.

Everything runs in a throwaway home. The hc tests use a private hc session of
their own (never the user's core) and stop it afterwards. No real agent is
started: the wrappers are fake zsh functions that write down their arguments.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
JME = SRC / "profiles" / "jme.conf"
GAMEDEV = SRC / "packs" / "gamedev"
ROLES = ["audio-engineer", "environment-artist", "game-designer", "gameplay-engineer", "playtester", "release-manager",
         "simulation-engineer", "test-reviewer", "track-builder", "ui-ux-designer", "vehicle-artist", "visual-reviewer"]
CORE_ROLES = ["release-manager", "test-reviewer", "ui-ux-designer", "visual-reviewer"]
COORDINATOR = "coordinator"  # no worker: it runs them for the root. Its own tests are in test_coordinator.py
DESIGN_SKILLS = ["visual-consistency", "interaction-design", "design-system", "visual-regression"]
MODEL_SKILLS = ["model-building", "uv-and-paint"]
AUDIO_SKILLS = ["sampled-engine-sound", "loudness-listening-qa", "music-sourcing", "audio-sources"]
ASTRA = "codexjj --approve-for-me --no-daemon --model gpt-6.3-astra -c model_reasoning_effort=high"
FABLE_MAX = "claudejj --model fable --effort max --permission-mode auto"
OPUS_HIGH = "claudejj --model opus --effort high --permission-mode auto"
OPUS_MAX = "claudejj --model opus --effort max --permission-mode auto"
SONNET_HIGH = "claudejj --model sonnet --effort high --permission-mode auto"
BY_LABEL = {  # lighter launchers no role starts on: a dispatch asks for one (routing.md, section 5)
    "haiku-high": "claudejj --model haiku --effort high --permission-mode auto",
    "sonnet-medium": "claudejj --model sonnet --effort medium --permission-mode auto",
    "opus-low": "claudejj --model opus --effort low --permission-mode auto",
    "astra-low": "codexjj --approve-for-me --no-daemon --model gpt-6.3-astra -c model_reasoning_effort=low",
    "astra-medium": "codexjj --approve-for-me --no-daemon --model gpt-6.3-astra -c model_reasoning_effort=medium",
    "sol-medium": "codexjj --approve-for-me --no-daemon --model gpt-6.2-sol -c model_reasoning_effort=medium",
}
EXPECTED = {
    "vehicle-artist": ASTRA, "environment-artist": ASTRA, "visual-reviewer": ASTRA, "test-reviewer": ASTRA,
    "ui-ux-designer": ASTRA,
    "gameplay-engineer": OPUS_HIGH, "release-manager": SONNET_HIGH, "playtester": SONNET_HIGH,
    "simulation-engineer": OPUS_HIGH, "game-designer": OPUS_HIGH, "audio-engineer": OPUS_HIGH,
    "track-builder": OPUS_HIGH,
}
FAKE_ZSHRC = """\
codexjj() { print -r -- "codexjj|$PWD|$*" >> "$HOME/launch.log" }
claudejj() { print -r -- "claudejj|$PWD|$*" >> "$HOME/launch.log" }
"""
OTHER_USER = """\
[launcher:mine]
wrapper = my-claude
args = --model some-model --permission-mode manual

[launcher:mine-small]
wrapper = my-claude
args = --model small-model --effort low --permission-mode manual

[roles]
""" + "".join(f"{role} = mine\n" for role in [COORDINATOR, *ROLES])
LAST_ROW = "| `release-manager` | release-check, handoff |"
WEB_ROW = "| The site's pages, styles and build | `web-engineer` | measure-first, rendered-review, handoff |"


def add_role(copy: Path, role: str, launcher: str, row: str | None = None) -> Path:
    """Add a role to a copy of the source the way the guide says: role file, profile line, directory line."""
    shutil.copy(copy / "packs" / "gamedev" / "roles" / "gameplay-engineer.md", copy / "roles" / f"{role}.md")
    profile = copy / "profiles" / "jme.conf"
    profile.write_text(profile.read_text() + f"{role} = {launcher}\n")
    routing = copy / "routing.md"
    row = row or f"| Something else | `{role}` | measure-first, rendered-review, handoff |"
    routing.write_text(routing.read_text().replace(LAST_ROW, LAST_ROW + "\n" + row))
    return profile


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
        self.data = self.home / ".local" / "share" / "hivemind"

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

    def launch(self, role: str, cwd: Path | None = None, terminal: str | None = None) -> subprocess.CompletedProcess:
        """Run the template's command the way hc does: through sh. terminal: the address hc would give it."""
        env = dict(self.env, HC_TERMINAL_ID=terminal) if terminal else self.env
        return subprocess.run(["sh", "-c", self.command(role)], cwd=cwd or self.work, env=env,
                              capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)

    def log(self) -> list[str]:
        log = self.home / "launch.log"
        return log.read_text().splitlines() if log.exists() else []

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


def fake_hc(box: Sandbox, labels: dict | None) -> None:
    """A stand-in hc that answers `hc get <t> --json` with these labels, or fails when labels is None."""
    shim = box.shims / "hc"
    reply = "exit 1" if labels is None else "printf '%s\\n' " + shlex.quote(json.dumps({"address": "t9", "labels": labels}))
    shim.write_text(f'#!/bin/sh\n[ "$1" = get ] || exit 2\n{reply}\n')
    shim.chmod(0o755)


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

    def test_writes_thirteen_templates_and_stays_in_its_two_folders(self):
        self.installed()
        self.assertEqual(sorted(p.stem for p in self.box.templates.glob("*.md")), sorted([COORDINATOR, *ROLES]))
        for name in self.box.files():
            self.assertTrue(name == ".zshrc" or name.startswith(".config/herdr-core/templates/")
                            or name.startswith(".local/share/hivemind/"), name)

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
            self.assertIn("managed_by: hivemind", text)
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

    def test_every_worker_works_so_that_a_person_can_approve_it_and_never_gets_round_a_refusal(self):
        self.installed()
        for role in ROLES:
            text = (self.box.templates / f"{role}.md").read_text()
            self.assertIn("Never look for another way", text, role)  # the blind role too
            worker = ("one plain purpose each", "inside your own folder or the temporary folder you were given",
                      "never read it back from the agent program's own session files", "hc tells the root by itself")
            for needed in worker:
                (self.assertNotIn if role == "visual-reviewer" else self.assertIn)(needed, text, role)

    def test_a_handoff_says_what_blocked_the_job_and_how_it_was_settled(self):
        handoff = (SRC / "skills" / "handoff" / "SKILL.md").read_text()
        line = next(l for l in handoff.splitlines() if l.startswith("- **Blocked on the way:**"))
        for needed in ('or "none"', "who settled it", "proposed lesson"):
            self.assertIn(needed, line)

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
        profile = add_role(copy, "extra-role", "fable-high")
        done = self.box.install("install", "--profile", str(profile), src=copy)
        self.assertEqual(done.returncode, 0, done.stderr)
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

    def test_a_command_for_the_usage_that_no_account_would_use_or_that_is_empty_stops_the_install(self):
        profile = self.box.root / "mine.conf"
        for section, needed in (("[usage:my-cluade]\ncommand = my-usage\n", "no launcher has the wrapper 'my-cluade'"),
                                ("[usage:my-claude]\n", "needs command ="), ("[usage:my-claude]\ncommand =\n", "needs command =")):
            profile.write_text(OTHER_USER + section)
            done = self.box.install("install", "--profile", str(profile))
            self.assertEqual(done.returncode, 1, section)
            self.assertIn(needed, done.stderr)
            self.assertEqual(self.box.files().keys(), {".zshrc"})
        profile.write_text(OTHER_USER + "[usage:my-claude]\ncommand = my-usage --json | tail -1\n")
        self.assertEqual(self.box.install("install", "--profile", str(profile)).returncode, 0)

    def test_xdg_folders_are_honoured(self):
        self.box.env.update(XDG_CONFIG_HOME=str(self.box.root / "cfg"), XDG_DATA_HOME=str(self.box.root / "dat"))
        self.installed()
        self.assertTrue((self.box.root / "cfg" / "herdr-core" / "templates" / "vehicle-artist.md").is_file())
        self.assertTrue((self.box.root / "dat" / "hivemind" / "bin" / "launch").is_file())
        self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_verify_and_snippet(self):
        self.assertEqual(self.box.install("verify", "--skip-hc").returncode, 1)  # not installed
        self.installed()
        done = self.box.install("verify", "--skip-hc")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("ok: codexjj is a function", done.stdout)
        self.assertIn(f"ok: source checkout {SRC}", done.stdout)
        self.assertIn(f"launcher opus-high: {OPUS_HIGH} (usual for: audio-engineer, coordinator, game-designer, "
                      "gameplay-engineer, simulation-engineer, track-builder)", done.stdout)
        self.assertIn(f"launcher sonnet-high: {SONNET_HIGH} (usual for: playtester, release-manager)", done.stdout)
        self.assertIn(f"launcher opus-max: {OPUS_MAX} (usual for: no role; by label only)", done.stdout)
        self.assertIn(f"launcher fable-max: {FABLE_MAX} (usual for: no role; by label only)", done.stdout)
        for name, command in BY_LABEL.items():
            self.assertIn(f"launcher {name}: {command} (usual for: no role; by label only)", done.stdout)
        snippet = self.box.install("snippet").stdout
        for page in ("agent.md", "routing.md", "examples/project-context.md"):
            self.assertIn(f"`{self.box.data / page}`", snippet)
            self.assertTrue((self.box.data / page).is_file(), page)
        for needed in ("project-only", "shared", "no change", "run log", "discussion", "path ownership",
                       "launcher", "downstream", "context index"):
            self.assertIn(needed, snippet)
        manifest = json.loads((self.box.data / "manifest.json").read_text())
        self.assertEqual((manifest["source"], manifest["profile"]), (str(SRC), str(JME)))
        for key in ("source_commit", "source_remote", "source_branch", "source_repo"):
            self.assertIn(key, manifest)
        if manifest["source_repo"]:  # in a checkout: the repository holds this folder, or it is a worktree of it
            self.assertTrue(Path(manifest["source_repo"]).is_dir())
            self.assertTrue(manifest["source_commit"])
        (self.box.data / "bin" / "launch").write_text("#!/bin/sh\n")
        self.assertIn("changed since install", self.box.install("verify", "--skip-hc").stderr)

    def test_verify_says_when_the_source_checkout_is_gone_and_still_passes(self):
        copy = self.box.root / "src"
        shutil.copytree(SRC, copy)
        self.assertEqual(self.box.install("install", "--profile", str(copy / "profiles" / "jme.conf"), src=copy).returncode, 0)
        shutil.rmtree(copy)
        done = self.box.install("verify", "--skip-hc")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f"warning: the source checkout {copy} is gone", done.stdout)
        self.assertIn("0 fault(s)", done.stdout)

    def test_routing_pages_and_one_file_for_each_launcher_are_installed(self):
        self.installed()
        for page in ("routing.md", "model-outcomes.md", "examples/project-context.md"):
            self.assertEqual((self.box.data / page).read_bytes(), (SRC / page).read_bytes(), page)
        self.assertEqual(sorted(p.name for p in (self.box.data / "launchers").iterdir()),
                         ["astra-high", "astra-low", "astra-medium", "fable-high", "fable-max", "haiku-high",
                          "opus-high", "opus-low", "opus-max", "sol-medium", "sonnet-high", "sonnet-medium"])
        for name, command in {"opus-high": OPUS_HIGH, **BY_LABEL}.items():
            self.assertEqual((self.box.data / "launchers" / name).read_text().split("\n"), command.split() + [""], name)

    def test_the_directory_must_match_the_roles_or_nothing_is_installed(self):
        for change, complaint in (
                (lambda text: text.replace("| `audio-engineer` |", "| `sound-person` |"), "role 'audio-engineer' has no line"),
                (lambda text: text.replace("music-sourcing, audio-sources, measure-first", "measure-first"),
                 "role 'audio-engineer': it lists skills"),
                (lambda text: text.replace("| `visual-reviewer` | none |", "| `visual-reviewer` | handoff |"),
                 "role 'visual-reviewer'")):
            copy = Path(tempfile.mkdtemp(dir=self.box.root))
            shutil.copytree(SRC, copy / "src")
            routing = copy / "src" / "routing.md"
            changed = change(routing.read_text())
            self.assertNotEqual(changed, routing.read_text(), complaint)
            routing.write_text(changed)
            done = self.box.install("install", "--profile", "profiles/jme.conf", src=copy / "src")
            self.assertEqual(done.returncode, 1, complaint)
            self.assertIn(complaint, done.stderr)
            self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_the_shipped_profile_starts_no_role_on_max_or_on_a_model_above_opus(self):
        text = JME.read_text()
        roles = text.split("\n[roles]\n")[1]
        for by_label in ("opus-max", "fable-high", "fable-max", *BY_LABEL):
            self.assertIn(f"[launcher:{by_label}]", text)
            self.assertNotIn(by_label, roles)
        given = {l.split(" = ")[1] for l in roles.splitlines() if " = " in l and not l.startswith("#")}
        self.assertEqual(given, {"astra-high", "opus-high", "sonnet-high"})
        self.assertNotIn("--fallback-model", "".join(l for l in text.splitlines() if not l.startswith("#")))

    def test_every_workers_role_says_where_long_output_goes(self):
        self.installed()
        blind = [role for role in ROLES if (self.box.data / "roles" / role).read_text() == "blind\n"]
        self.assertEqual(blind, ["visual-reviewer"])  # it opens its pictures and runs nothing that prints much
        for role in ROLES:
            if role not in blind:
                text = (self.box.templates / f"{role}.md").read_text()
                for needed in ("Send output that may be long to a file in your own scratch folder, and read that file in parts",
                               "leave that copy alone", "stops you at a permission question"):
                    self.assertIn(needed, text, role)

    def test_the_audio_engineer_reads_its_four_skills_and_keeps_two_kinds_of_source_apart(self):
        self.installed()
        text = (self.box.templates / "audio-engineer.md").read_text()
        for skill in AUDIO_SKILLS + ["measure-first", "handoff"]:
            self.assertIn(f"skills/{skill}/SKILL.md", text)
        for needed in ("lessons/audio.md", "lessons/all.md", "Keep licensed assets apart from synthetic sources",
                       "You cannot hear", "Label what is not proven", "hc send <root>"):
            self.assertIn(needed, text)
        for role in ROLES:  # the audio skills are the audio engineer's alone
            if role != "audio-engineer":
                other = (self.box.templates / f"{role}.md").read_text()
                for skill in AUDIO_SKILLS:
                    self.assertNotIn(f"skills/{skill}/", other, role)
        sources = (GAMEDEV / "skills" / "audio-sources" / "SKILL.md").read_text()
        for needed in ("**Licensed asset:**", "**Synthetic source:**", "Two folders, never one", "takes the stricter kind"):
            self.assertIn(needed, sources)
        self.assertGreaterEqual((GAMEDEV / "skills" / "sampled-engine-sound" / "SKILL.md").read_text().count("*Hypothesis:*"), 3)
        for line in (GAMEDEV / "lessons" / "audio.md").read_text().splitlines():
            if line.startswith("- "):
                self.assertIn("*Evidence:*", line)

    def test_the_playtester_plays_and_reports_and_leaves_feel_and_fixes_to_others(self):
        self.installed()
        text = (self.box.templates / "playtester.md").read_text()
        for needed in ("skills/playtest-run/SKILL.md", "skills/measure-first/SKILL.md", "skills/handoff/SKILL.md",
                       "You do not judge feel", "You do not fix what you find", "Reproduce before you report",
                       "Untried is not passed", "hc send <root>"):
            self.assertIn(needed, text)
        skill = (GAMEDEV / "skills" / "playtest-run" / "SKILL.md").read_text()
        for needed in ("Run it twice before trusting it", "shortest steps", "Blocked means untested",
                       "Know, Play/test, Decide, Pending/excluded", "Never write the person's answer for them"):
            self.assertIn(needed, skill)
        for role in ROLES:  # the playtest skill is the playtester's alone
            if role != "playtester":
                self.assertNotIn("skills/playtest-run/", (self.box.templates / f"{role}.md").read_text(), role)

    def test_the_test_reviewer_breaks_the_change_reports_and_keeps_nothing(self):
        self.installed()
        text = (self.box.templates / "test-reviewer.md").read_text()
        for needed in ("skills/test-review/SKILL.md", "skills/handoff/SKILL.md", "Make the tests fail",
                       "never committed", "You do not fix the tests or the code", "You do not judge the design",
                       "hc send <root>"):
            self.assertIn(needed, text)
        skill = (SRC / "skills" / "test-review" / "SKILL.md").read_text()
        for needed in ("Run the new tests on the starting commit", "Break the change on purpose",
                       "`tests hold`", "`tests are weak`", "`could not review`", "edited, skipped, loosened or deleted"):
            self.assertIn(needed, skill)
        guide = (SRC / "agent.md").read_text()
        self.assertIn("dispatch a `test-reviewer` in a worktree of its own", guide)
        self.assertIn("a different model from the one that wrote the change", guide)

    def test_the_ui_ux_designer_follows_the_authority_and_never_approves_its_own_work(self):
        self.installed()
        text = (self.box.templates / "ui-ux-designer.md").read_text()
        for skill in DESIGN_SKILLS + ["rendered-review", "blind-review", "handoff"]:
            self.assertIn(f"skills/{skill}/SKILL.md", text)
        for needed in ("Find the style authority first", "Evidence before proposals", "Never approve your own work",
                       "in their words, with the date", "neither designed nor built it", "You design, an engineer builds",
                       "Protect QA files", "Stop at the approval line", "hc send <root>"):
            self.assertIn(needed, text)
        for role in ROLES:  # the design skills are the designer's alone: no other role changed
            if role != "ui-ux-designer":
                other = (self.box.templates / f"{role}.md").read_text()
                for skill in DESIGN_SKILLS:
                    self.assertNotIn(f"skills/{skill}/", other, role)

    def test_the_design_skills_show_evidence_first_and_leave_approval_to_the_person(self):
        self.installed()
        for skill, needed in {
                "visual-consistency": ("Name the authority", "is a fact, not an approval", "Only now propose",
                                       "`breaks the authority`", "`authority is silent`", "`agreed exception`"),
                "interaction-design": ("Walk it as it is", "**State table.**", "Every input the project supports",
                                       "empty, loading, error", "**Write the acceptance checks**", "untested with people"),
                "design-system": ("It belongs to this project", "`approved`", "`proposed`", "`in use, not approved`",
                                  "Only the person moves an entry to `approved`", "**Approved screenshots.**",
                                  "**Reuse before you add.**", "The root releases it", "never overwritten"),
                "visual-regression": ("neither designed nor built", "screens, states, inputs and resolutions",
                                      "the way a person reaches it", "the running product", "Never update a baseline to pass",
                                      "`no baseline`", "`regression`", "`not seen`", "never the previous build")}.items():
            text = (self.box.data / "skills" / skill / "SKILL.md").read_text()
            for words in needed:
                self.assertIn(words, text, skill)

    def test_the_designer_needs_nothing_from_a_pack_and_names_no_kind_of_project_as_its_own(self):
        header = (SRC / "roles" / "ui-ux-designer.md").read_text().split("---")[1]
        listed = {k.strip(): [n.strip() for n in v.split(",")] for k, _, v in
                  (line.partition(":") for line in header.strip().splitlines())}
        for skill in listed["skills"]:
            self.assertTrue((SRC / "skills" / skill / "SKILL.md").is_file(), skill)
        for lesson in listed["lessons"]:
            self.assertTrue((SRC / "lessons" / f"{lesson}.md").is_file(), lesson)
        for path in [SRC / "roles" / "ui-ux-designer.md"] + [SRC / "skills" / s / "SKILL.md" for s in DESIGN_SKILLS]:
            for word in ("gameplay", "vehicle", "the player", "opus", "astra"):
                self.assertNotIn(word, path.read_text().lower(), path)

    def test_a_handoff_reports_downstream_consumers_without_touching_them(self):
        handoff = (SRC / "skills" / "handoff" / "SKILL.md").read_text()
        for needed in ("**Downstream:**", "its commit, each consumer", "The root schedules it",
                       "Never edit a consumer outside your scope"):
            self.assertIn(needed, handoff)

    def test_the_folder_holds_no_personal_paths(self):
        for path in SRC.rglob("*"):
            if path.is_file() and path != JME and not {".git", "__pycache__", "tests"} & set(path.relative_to(SRC).parts):
                text = path.read_text()
                for personal in ("/Users/", "~/personal", "~/Duel", ".claude-jj", ".codex-jj"):
                    self.assertNotIn(personal, text, path)


class PackTest(Base):
    def test_the_core_holds_what_every_project_uses_and_the_pack_holds_the_game(self):
        self.assertEqual(sorted(p.stem for p in (SRC / "roles").glob("*.md")), sorted([COORDINATOR, *CORE_ROLES]))
        self.assertEqual(sorted(p.stem for p in (GAMEDEV / "roles").glob("*.md")),
                         sorted(set(ROLES) - set(CORE_ROLES)))
        self.assertEqual(sorted(p.parent.name for p in (GAMEDEV / "skills").glob("*/SKILL.md")),
                         sorted(AUDIO_SKILLS + MODEL_SKILLS + ["identification-check", "mesh-checks", "playtest-run", "track-building"]))
        self.assertEqual(sorted(p.stem for p in (GAMEDEV / "lessons").glob("*.md")), ["art", "audio", "game-design", "track", "vehicle-art"])

    def test_both_artists_read_both_modelling_skills(self):
        self.installed()
        for name in MODEL_SKILLS:
            skill = self.box.data / "skills" / name / "SKILL.md"
            self.assertEqual(skill.read_text(), (GAMEDEV / "skills" / name / "SKILL.md").read_text())
            for role in ROLES:
                template = (self.box.templates / f"{role}.md").read_text()
                self.assertEqual(f"`{skill}`" in template, role in ("vehicle-artist", "environment-artist"), role)

    def test_a_pack_installs_side_by_side_with_the_core(self):
        self.installed()
        for name in ("skills/handoff/SKILL.md", "skills/mesh-checks/SKILL.md", "lessons/all.md", "lessons/audio.md"):
            self.assertTrue((self.box.data / name).is_file(), name)
        self.assertFalse((self.box.data / "packs").exists())

    def test_the_same_name_in_two_places_stops_the_install(self):
        copy = self.box.root / "src"
        shutil.copytree(SRC, copy)
        (copy / "packs" / "web" / "skills" / "handoff").mkdir(parents=True)
        shutil.copy(copy / "skills" / "handoff" / "SKILL.md", copy / "packs" / "web" / "skills" / "handoff" / "SKILL.md")
        done = self.box.install("install", "--profile", "profiles/jme.conf", src=copy)
        self.assertEqual(done.returncode, 1)
        self.assertIn("two skills are named 'handoff'", done.stderr)
        self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_an_install_under_the_old_name_is_named_and_removed_with_legacy(self):
        self.installed()
        old = self.box.data.with_name("gamedev-agent")
        self.box.data.rename(old)  # the same files and manifest, as the old name left them
        record = json.loads((old / "manifest.json").read_text())
        files = {}
        for name in record["files"]:
            path = Path(name.replace(str(self.box.data) + "/", str(old) + "/"))
            path.write_bytes(path.read_bytes().replace(b"hivemind", b"gamedev-agent"))
            files[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        (old / "manifest.json").write_text(json.dumps(dict(record, files=files)))
        done = self.box.install("install", "--profile", str(JME))
        self.assertEqual(done.returncode, 1)
        self.assertIn("uninstall --legacy", done.stderr)
        self.assertFalse(self.box.data.exists())
        self.assertEqual(self.box.install("uninstall", "--legacy").returncode, 0)
        self.assertEqual(list(self.box.files()), [".zshrc"])
        self.installed()
        self.assertEqual(self.box.install("verify", "--skip-hc").returncode, 0)


class LessonPruningTest(Base):
    def copy_with(self, extra: int) -> Path:
        copy = Path(tempfile.mkdtemp(dir=self.box.root)) / "src"
        shutil.copytree(SRC, copy)
        path = copy / "lessons" / "all.md"
        have = sum(1 for line in path.read_text().splitlines() if line.startswith("- **"))
        path.write_text(re.sub(r"(?m)^Next number: \d+\.$", "Next number: 1000.", path.read_text()) + "".join(
            f"- **all-{100 + n} · Made-up rule {n}.** Why. *Evidence:* nowhere, not yet located.\n" for n in range(30 + extra - have)))
        return copy

    def test_every_lessons_file_is_read_by_a_role_and_is_a_scope_that_the_pages_name(self):
        self.installed()
        roles = {role: (self.box.templates / f"{role}.md").read_text() for role in ROLES}
        scopes = next(line for line in (SRC / "skills" / "handoff" / "SKILL.md").read_text().splitlines() if "**Proposed lessons:**" in line)
        for path in (self.box.data / "lessons").glob("*.md"):
            if path.stem == "README":
                continue
            self.assertTrue([role for role, text in roles.items() if f"lessons/{path.name}`" in text], path.name)
            self.assertIn(f"`{path.stem}`", scopes)
            self.assertIn(f"`{path.name}`", (SRC / "lessons" / "README.md").read_text())
            for line in [line for line in path.read_text().splitlines() if line.startswith("- ")]:
                self.assertRegex(line, r"^- \*\*.+\*\* .+ \*Evidence:\* .+", line)
        self.assertIn("lessons/game-design.md`", roles["game-designer"])
        self.assertIn("lessons/engineering.md`", roles["game-designer"])

    def test_no_lessons_file_is_over_the_limit_and_a_full_one_still_installs(self):
        done = self.box.install("lessons")
        self.assertEqual(done.returncode, 0, done.stderr)
        counts = dict(re.findall(r"^([a-z-]+): (\d+) of 30 ", done.stdout, re.M))
        self.assertEqual(sorted(counts), ["all", "art", "audio", "engineering", "game-design", "release", "track", "vehicle-art"])
        self.assertTrue(all(int(n) <= 30 for n in counts.values()), counts)
        self.assertNotIn("warning:", self.installed().stdout)
        copy = self.copy_with(-6)
        done = self.box.install("install", "--profile", "profiles/jme.conf", src=copy)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("warning: lessons/all.md has 24 of 30 entries", done.stdout)
        self.assertIn("all: 24 of 30 (lessons/all.md)  NEARLY FULL", self.box.install("lessons", src=copy).stdout)
        copy = self.copy_with(0)
        self.assertEqual(self.box.install("install", "--profile", "profiles/jme.conf", src=copy).returncode, 0)
        listed = self.box.install("lessons", src=copy).stdout
        self.assertIn("all: 30 of 30 (lessons/all.md)  FULL: the next lesson needs one merged or removed", listed)
        self.assertIn("Made-up rule 0. (unproven)", listed)

    def test_one_lesson_too_many_stops_the_install_until_one_goes(self):
        copy = self.copy_with(1)
        done = self.box.install("install", "--profile", "profiles/jme.conf", src=copy)
        self.assertEqual(done.returncode, 1)
        self.assertIn("at most 30 entries: lessons/all.md has 31", done.stderr)
        self.assertIn("Merge two entries or remove one", done.stderr)
        self.assertEqual(list(self.box.files()), [".zshrc"])

    def test_a_handoff_says_which_lessons_were_used_and_the_guide_says_what_goes_first(self):
        handoff = (SRC / "skills" / "handoff" / "SKILL.md").read_text()
        self.assertLess(handoff.index("**Lessons used:**"), handoff.index("**Proposed lessons:**"))
        self.assertIn("do not list one out of politeness", handoff)
        for page in ("agent.md", "lessons/README.md"):
            text = (SRC / page).read_text()
            for needed in ("at most 30", "from 24", "install.py lessons", "reported wrong", "**not yet located**",
                           "now enforced by a test", "merge"):
                self.assertIn(needed, text.replace("Merge", "merge") if needed == "merge" else text, f"{page}: {needed}")


class DependentWorkTest(Base):
    """Free parts run at once; what builds on another job waits for its release. Read from the installed
    copies, by the paths each role's own template gives, because that is all a worker sees."""

    def reads(self, role: str) -> tuple[str, dict[str, str]]:
        """A role's template, and the text of every skill it points at."""
        text = (self.box.templates / f"{role}.md").read_text()
        paths = re.findall(r"`(/[^`]+/skills/([a-z-]+)/SKILL\.md)`", text)
        return text, {name: Path(path).read_text() for path, name in paths}

    def holds(self, text: str, *needed: str) -> None:
        for words in needed:
            self.assertIn(words, text)

    def test_every_worker_is_told_what_to_hold_and_what_not_to(self):
        self.installed()
        for role in ROLES:
            text, skills = self.reads(role)
            if role == "visual-reviewer":  # blind: it must not learn that anything waits for anything
                self.assertNotIn("Build only on what has been released", text)
                continue
            self.holds(text, "Build only on what has been released", "do the parts marked free now",
                       "names the version and commit", "never a draft, a guess or a choice of your own",
                       "Work that needs nothing from another job is not held")
            self.holds(skills["handoff"], "**Built on:**", "**Published for other jobs:**", "still held",
                       "`partly done`")

    def test_the_engine_specialist_publishes_a_version_with_what_was_measured(self):
        self.installed()
        text, skills = self.reads("simulation-engineer")
        self.assertIn("numbers another job will build on", text)  # the line that makes it open the skill
        self.holds(skills["measure-first"], "Publish a version", "the decision it carries out",
                   "measured on the running result, not the settings you meant", "is a new version",
                   "The root releases it")

    def test_the_audio_engineer_derives_from_the_released_engine_and_prepares_meanwhile(self):
        self.installed()
        _text, skills = self.reads("audio-engineer")
        self.holds(skills["sampled-engine-sound"], "## Which engine", "The engine is not yours to choose",
                   "revs, load and gear changes", "**Free now:**", "**Held until the release:**",
                   "the voice, the clips and their tests", "already settled in the game", "stale")
        self.assertIn("released version", skills["measure-first"])

    def test_the_root_writes_each_wait_in_the_log_with_every_field(self):
        self.installed()
        routing = (self.box.data / "routing.md").read_text()
        section = routing.split("### Work that waits for other work")[1].split("\n## ")[0]
        self.holds(section, "The person and the root", "**No line, no hold.**", "is not a release", "`stale`",
                   "simulation-engineer", "audio-engineer", "not a game", "Hold parts, not whole jobs")
        lines = [l for l in fenced("text", "routing.md") if " waits for " in l]
        self.assertGreaterEqual(len(lines), 2)  # the engine, and one that is not audio
        self.assertTrue(any("audio" not in l and "voice" not in l for l in lines))
        for line in lines:
            fields = [part.split(":")[0] for part in line.split(" · ")[1:]]
            self.assertEqual(fields, ["decision", "source", "needs", "released by", "now", "held"], line)
        released = [l for l in fenced("text", "routing.md") if re.match(r"J\d+ released v\d", l)]
        self.assertGreaterEqual(len(released), 2)  # a first release, and a changed one that names what is stale
        for line in released:
            self.assertRegex(line, r" at [0-9a-f]{7} · ")
        self.assertTrue(any("stale" in l and "changed:" in l for l in released))
        self.assertIn("what it waits for", (self.box.data / "agent.md").read_text())
        self.assertIn("open decision", self.box.install("snippet").stdout)


class IdentificationTest(Base):
    """No vehicle is modelled from a concept until two reviewers who know nothing have said what they recognise.
    Read from the installed copies, because that is all the artist and the root see."""

    def setUp(self):
        super().setUp()
        self.installed()
        self.artist = (self.box.templates / "vehicle-artist.md").read_text()
        self.skill = (self.box.data / "skills" / "identification-check" / "SKILL.md").read_text()
        self.routing = (self.box.data / "routing.md").read_text()
        self.section = self.routing.split("### A vehicle, from concept to model")[1].split("\n### ")[0]
        self.question = re.search(r"^> (.+)$", self.skill, re.M).group(1)

    def test_the_vehicle_artist_holds_modelling_until_the_check_is_released(self):
        self.assertIn("skills/identification-check/SKILL.md", self.artist)
        for needed in ("No modelling before the identification check", "blockout included", "You do not start the reviewers"):
            self.assertIn(needed, self.artist)
        for needed in ("before any modelling", "blockout included", "The root starts the reviewers"):
            self.assertIn(needed, self.skill)
        for role in ROLES:  # the reviewer above all must not learn what the check is for
            if role != "vehicle-artist":
                self.assertNotIn("identification", (self.box.templates / f"{role}.md").read_text().lower(), role)

    def test_the_question_is_neutral_and_asks_for_a_name_if_any_confidence_and_evidence(self):
        for needed in ("if anything", "how confident", "low, medium or high", "visible features", "If nothing, say so"):
            self.assertIn(needed, self.question)
        for leading in ("concept", "similar", "copy", "copied", "original", "resembl", "avoid", "brand", "should",
                        "game", "design", "legal", "fictional"):
            self.assertNotIn(leading, self.question.lower())

    def test_two_fresh_reviewers_get_the_same_question_each_in_a_folder_of_its_own(self):
        runs = [shlex.split(l) for l in fenced("sh", "routing.md") if l.startswith("hc run") and self.question in l]
        self.assertEqual(len(runs), 2)
        self.assertEqual({r[-2] for r in runs}, {"visual-reviewer"})
        folders = [r[r.index("--cwd") + 1] for r in runs]
        names = [r[r.index("--name") + 1] for r in runs]
        self.assertEqual((len(set(folders)), len(set(names))), (2, 2))
        briefs = set()
        for run, folder, name in zip(runs, folders, names):
            image = re.match(r"Image: (/\S+\.png)\. ", run[-1]).group(1)
            self.assertEqual(str(Path(image).parent), folder)  # the picture is in the reviewer's own folder
            self.assertRegex(Path(image).name, r"^picture-\d+\.png$")
            for told in (image, name, folder):  # a terminal can read its own name and folder
                self.assertNotRegex(told, "nettle|gorse|ident|concept|car|vehicle")
            briefs.add(run[-1].replace(folder, ""))
        self.assertEqual(len(briefs), 1)
        for needed in ("**Two fresh `visual-reviewer` terminals for each concept.**", "Neither sees the other's answer",
                       "no references, no names, no brief", "a neutral file name", "Crop away titles",
                       "hidden text", "does not count"):
            self.assertIn(needed, self.skill)

    def test_each_result_has_one_way_on_and_only_the_person_settles_an_ambiguous_one(self):
        rows = dict(re.findall(r"^\| `([a-z ]+)` \| .+? \| (.+?) \|$", self.skill, re.M))
        self.assertEqual(sorted(rows), ["ambiguous", "converging", "none named"])
        self.assertIn("may start", rows["none named"])
        for needed in ("held", "features both reviewers cited", "two new reviewers"):
            self.assertIn(needed, rows["converging"])
        for needed in ("held", "the person decides"):
            self.assertIn(needed, rows["ambiguous"])
        for needed in ("whatever the confidence", "belongs to that exact picture", "Never ask again until"):
            self.assertIn(needed, self.skill)

    def test_routing_holds_the_model_job_and_logs_every_check(self):
        for needed in ("before the modelling part of any `vehicle-artist` job is released", "blockout included",
                       "`identification-check`", "the person decides", "two new reviewers"):
            self.assertIn(needed, self.section)
        waits = [l for l in fenced("text", "routing.md") if " waits for " in l and "identification" in l]
        self.assertEqual(len(waits), 1)
        self.assertIn("held: blockout", waits[0])
        logged = [l for l in fenced("text", "routing.md") if re.match(r"J\d+ identification · ", l)]
        seen = set()
        for line in logged:
            self.assertRegex(line, r"^J\d+ identification · \S+\.png at [0-9a-f]{7} · j\d+-look-\d: .+ · j\d+-look-\d: .+"
                                   r" · (none named|converging|ambiguous) · modelling (released|held)")
            result = re.search(r" · (none named|converging|ambiguous) · modelling (released|held)", line).groups()
            seen.add(result)
        self.assertEqual(seen, {("none named", "released"), ("converging", "held"), ("ambiguous", "held")})
        reviewers = [n for l in logged for n in re.findall(r"j\d+-look-\d", l)]
        self.assertEqual(len(reviewers), len(set(reviewers)))  # a second round never goes back to a first-round reviewer
        guide = (self.box.data / "agent.md").read_text()
        self.assertIn("**A vehicle concept is checked before it is modelled.**", guide)

    def test_it_stays_apart_from_matching_the_shape_and_promises_nothing_in_law(self):
        for text in (self.skill, self.section):
            self.assertIn("reference-match", text)
            self.assertIn("not a legal opinion", text)
        self.assertIn("Neither result stands in for the other", self.skill)
        for word in ("safe to use", "infring", "cleared", "copyright"):
            for text in (self.section, self.skill.split("Never write")[0]):
                self.assertNotIn(word, text.lower())


class PictureGateTest(Base):
    """The approved picture wins: whoever builds, checks, asks strangers or reviews is told the same, and none of them something softer.
    Read from the installed copies, because that is all a worker and the root see."""

    def setUp(self):
        super().setUp()
        self.installed()

    def page(self, name: str) -> str:
        return (self.box.data / name).read_text()

    def skill(self, name: str) -> str:
        return self.page(f"skills/{name}/SKILL.md")

    def test_the_model_passes_the_gate_at_the_blockout_and_before_the_handoff(self):
        text = self.skill("model-building")
        gate = text.split("## The gate: the approved picture wins")[1].split("\n## ")[0]
        for needed in ("at the first blockout", "again on the exact export before the handoff", "at one scale", "List every difference",
                       "Put each one right, or stop and ask", "the person's yes", "is not a pass", "out of sight", "`842aa18`", "`117642a`"):
            self.assertIn(needed, gate)
        order = text.split("## Look in order, then hold")[1]
        self.assertEqual(order.count("the gate"), 2)
        self.assertNotIn("remaining differences", text)
        clash = next(l for l in text.splitlines() if "**When they clash**" in l)
        for needed in ("out of sight", "never moves the outline", "stop"):
            self.assertIn(needed, clash)

    def test_the_other_skills_say_the_same(self):
        match = self.skill("reference-match")
        for needed in ("a question to the root before any modelling", "No tolerance excuses", "the person's yes",
                       "approved last governs", "take the middle and note it", "More than that is a question"):
            self.assertIn(needed, match)
        for name in ("reference-match", "blind-review"):
            self.assertNotIn("a decision already written down", self.skill(name), name)
        self.assertIn("the gate in `model-building`", self.skill("uv-and-paint"))
        self.assertIn("reference-match", self.skill("rendered-review"))

    def test_a_painted_model_is_measured_for_the_drawings_wear_and_glass(self):
        paint = self.skill("uv-and-paint")
        measure = paint.split("## Measure the drawing's wear and glass")[1].split("\n## ")[0]
        for needed in ("never how much", "as a share of the visible paint", "how dark", "its soft light",
                       "side by side", "No wear where the drawing has none"):
            self.assertIn(needed, measure)
        for needed in ("materials the game replaces", "glass.gdshader"):
            self.assertIn(needed, paint)
        gate = self.skill("model-building").split("## The gate: the approved picture wins")[1].split("\n## ")[0]
        self.assertIn("amount of wear and the glass", gate)

    def test_strangers_never_change_what_the_person_approved(self):
        rows = dict(re.findall(r"^\| `([a-z ]+)` \| .+? \| (.+?) \|$", self.skill("identification-check"), re.M))
        routing = next(l for l in self.page("routing.md").splitlines() if l.startswith("|") and "`converging`" in l)
        for text in (rows["converging"], routing):
            self.assertIn("nobody has approved", text)
            self.assertIn("nothing is changed", text)
        self.assertIn("what gives it away", rows["converging"])
        self.assertIn("never changes what an approved picture shows", self.skill("blind-review"))

    def test_whoever_reviews_opens_the_overlay_and_sends_an_unasked_difference_back(self):
        guide = self.page("agent.md")
        review = guide.split("### 7.14 ")[1].split("\n### ")[0]
        for needed in ("**The approved picture wins.**", "before you read the worker's", "the person's yes", "goes back"):
            self.assertIn(needed, review)
        self.assertIn("never tells a worker to leave an approved picture", guide.split("### 7.5 ")[1].split("\n### ")[0])


class TrackTest(Base):
    """A road to be driven: one role lays it and measures what a driver will feel, another makes the place look right.
    Read from the installed copies, because that is all a worker and the root see."""

    PARTS = ("Bumps and undulations", "Lean with the bend", "Lean against the bend", "Straights and climbs",
             "Flow and rhythm", "Width, pinches and a slower way", "Cautions", "Road ends", "Put it before the person")
    PROPS = ("Why it is there", "Clear of the cars", "On the ground", "Not through anything", "Solid where it looks solid",
             "Hides nothing", "What it costs to draw")

    def setUp(self):
        super().setUp()
        self.installed()
        self.role = (self.box.templates / "track-builder.md").read_text()
        self.skill = (self.box.data / "skills" / "track-building" / "SKILL.md").read_text()

    def part(self, title: str) -> str:
        """What the skill says under one heading, as far as the next."""
        self.assertIn(f"# {title}\n", self.skill)
        return re.split(r"^#+ ", self.skill.split(f"# {title}\n", 1)[1], maxsplit=1, flags=re.M)[0]

    def test_whoever_lays_a_road_gets_the_skill_and_the_lessons_and_no_other_role_does(self):
        for needed in ("skills/track-building/SKILL.md", "skills/measure-first/SKILL.md", "skills/handoff/SKILL.md",
                       "lessons/track.md", "lessons/all.md", "You cannot drive it", "untried", "beside the old one",
                       "Say what got less", "hc send <root>"):
            self.assertIn(needed, self.role)
        for role in ROLES:
            if role != "track-builder":
                other = (self.box.templates / f"{role}.md").read_text()
                self.assertNotIn("track-building", other, role)
                self.assertNotIn("lessons/track.md", other, role)
        lessons = [l for l in (self.box.data / "lessons" / "track.md").read_text().splitlines() if l.startswith("- ")]
        self.assertGreaterEqual(len(lessons), 5)
        for line in lessons:
            self.assertRegex(line, r"^- \*\*.+\*\* .+ \*Evidence:\* .*(\d{4}|\*\*not yet located)", line)

    def test_each_part_of_a_road_is_something_to_do_and_something_to_check(self):
        for title in self.PARTS + self.PROPS:
            part = self.part(title)
            for needed in ("- **Do:** ", "- **Check:** "):
                self.assertIn(needed, part, title)
        self.assertIn("smoothest line", self.part("Bumps and undulations"))  # one easy side undoes a rough stretch
        self.assertIn("before it bends", self.part("Lean with the bend"))
        self.assertIn("the same way", self.part("Lean against the bend"))
        self.assertIn("not only the steepest", self.part("Straights and climbs"))
        self.assertIn("before you change the road", self.part("Cautions"))
        self.assertIn("carry on", self.part("Road ends"))

    def test_the_sums_on_paper_give_the_answers_written_beside_them(self):
        paper = self.part("Before you lay anything")

        def example(pattern: str) -> list[float]:
            found = re.search(pattern, paper)
            self.assertIsNotNone(found, pattern)
            return [float(number) for number in found.groups()]

        kmh, radius, pull = example(r"([\d.]+) km/h round ([\d.]+) m: ([\d.]+) g")
        exact = (kmh / 3.6) ** 2 / (9.81 * radius)
        self.assertAlmostEqual(pull, exact, delta=0.005)
        rolls, hidden, in_100 = example(r"rolls ([\d.]+) degrees a g hides ([\d.]+) degrees of lean, ([\d.]+) in 100")
        self.assertAlmostEqual(hidden, rolls * exact, delta=0.05)
        self.assertAlmostEqual(in_100, 100 * math.tan(math.radians(rolls * exact)), delta=0.5)
        high, long, kmh, felt, longer, less = example(
            r"([\d.]+) m high and ([\d.]+) m long at ([\d.]+) km/h: ([\d.]+) g\. ([\d.]+) m long: ([\d.]+) g")
        self.assertAlmostEqual(felt, 2 * high * (kmh / 3.6 / long) ** 2, delta=0.005)
        self.assertAlmostEqual(less, 2 * high * (kmh / 3.6 / longer) ** 2, delta=0.005)
        self.assertGreater(longer, long)  # the same height, longer: seen and hardly felt
        fast, safe, braking, metres = example(r"from ([\d.]+) km/h to ([\d.]+) at ([\d.]+) m/s²: ([\d.]+) m")
        self.assertAlmostEqual(metres, fast / 3.6 * 2 + ((fast / 3.6) ** 2 - (safe / 3.6) ** 2) / (2 * braking), delta=0.5)

    def test_it_measures_what_reaches_the_driver_and_trusts_no_measurement_untried(self):
        self.assertIn("a road they like", self.part("Before you lay anything"))
        for needed in ("the person's usual car", "on-and-off keys", "the whole road", "one they turned down",
                       "cannot tell the two apart", "from the driver's camera", "what got less"):
            self.assertIn(needed, self.part("Measure what a driver will feel"))
        steps = re.findall(r"^\d\. (.+)$", self.part("When something you built does not show"), re.M)
        order = ("the game loaded", "standing still", "Where does it come", "takes it away at speed", "Which line", "enough of it")
        self.assertEqual(len(steps), len(order), steps)
        for step, needed in zip(steps, order):
            self.assertIn(needed, step)
        for needed in ("fun", "fair", "questions for the person"):
            self.assertIn(needed, self.part("What no number says"))
        for needed in ("one key each", "what got less", "numbered questions", "nobody has driven it", "their words and the date"):
            self.assertIn(needed, self.part("Put it before the person"))

    def test_props_are_placed_by_one_role_made_by_the_other_and_every_one_is_measured(self):
        artist = (self.box.templates / "environment-artist.md").read_text()
        self.assertIn("You place each one and check it. The environment artist makes", self.part("Place the props"))
        self.assertIn("You also place what stands beside them", self.role)
        self.assertIn("the track builder places and checks them", artist)
        self.assertIn("`track-builder` places and checks them", (self.box.data / "routing.md").read_text())
        ground = self.part("On the ground")
        for needed in ("the most air under it and the deepest it goes in", "which way it faces", "the ground the game loaded"):
            self.assertIn(needed, ground)
        self.assertIn("`mesh-checks`", self.part("Not through anything"))  # so whoever places them is given it
        self.assertIn("skills/mesh-checks/SKILL.md", self.role)
        steps = re.findall(r"^\d\. (.+)$", self.part("Every one by numbers, then the worst by eye"), re.M)
        for step, needed in zip(steps, ("wrong on purpose", "not a sample", "did not cover", "the driver's view", "left out"), strict=True):
            self.assertIn(needed, step)

    def test_what_nobody_has_driven_is_marked_and_has_a_place_for_its_findings(self):
        place = self.part("Not yet proven")
        for needed in ("More than one slope across", "changes along", "Nobody has driven", "Findings go here"):
            self.assertIn(needed, place)

    def test_how_a_place_looks_and_how_a_road_drives_are_two_roles(self):
        rows = dict(re.findall(r"^\| (.+?) \| `([a-z-]+)` \|", (self.box.data / "routing.md").read_text(), re.M))
        subjects = {role: subject for subject, role in rows.items()}
        self.assertIn("looks", subjects["environment-artist"])
        self.assertIn("drive", subjects["track-builder"])
        self.assertNotIn("stage", subjects["environment-artist"])  # a stage is both, and the page says how it is split
        self.assertIn("**A new stage is two jobs.**", (self.box.data / "routing.md").read_text())
        artist = (self.box.templates / "environment-artist.md").read_text()
        for text, needed in ((artist, "how a road drives"), (self.role, "environment artist"), (self.role, "simulation engineer")):
            self.assertIn(needed, text.lower())
        guide = (self.box.data / "agent.md").read_text()
        for needed in ("The thirteen roles:", "and eight from the `gamedev` pack", "`track-builder`", "`track-building`"):
            self.assertIn(needed, guide)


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
        self.assertEqual(self.box.launch("audio-engineer").returncode, 0)
        self.assertEqual(self.box.log(), [f"my-claude|{self.box.work}|--model some-model --permission-mode manual"] * 2)
        self.assertIn("launcher mine-small: my-claude --model small-model --effort low --permission-mode manual "
                      "(usual for: no role; by label only)", self.box.install("verify", "--skip-hc").stdout)

    def test_another_user_picks_their_own_launcher_for_one_dispatch(self):
        self.assertEqual(self.box.install("install", "--profile", str(self.profile)).returncode, 0)
        fake_hc(self.box, {"job": "J4", "launcher": "mine-small"})
        self.assertEqual(self.box.launch("audio-engineer", terminal="t9").returncode, 0)
        fake_hc(self.box, {"job": "J5", "launcher": "opus-high"})  # Jamie's launcher: not in this user's profile
        self.assertEqual(self.box.launch("audio-engineer", terminal="t9").returncode, 78)
        self.assertEqual(self.box.log(), [f"my-claude|{self.box.work}|--model small-model --effort low --permission-mode manual"])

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


class LauncherLabelTest(Base):
    """One dispatch asks for another launcher with an hc label. Nothing installed changes, and nothing falls back."""

    def test_each_lighter_label_runs_its_wrapper_with_the_requested_model_and_effort(self):
        self.installed()
        for name, command in BY_LABEL.items():
            with self.subTest(launcher=name):
                fake_hc(self.box, {"launcher": name})
                done = self.box.launch("audio-engineer", terminal="t9")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.box.log()[-1], command.replace(" ", f"|{self.box.work}|", 1))

    def test_a_label_picks_the_launcher_for_that_terminal_only_and_rewrites_nothing(self):
        self.installed()
        before = self.box.files()
        fake_hc(self.box, {"job": "J6", "launcher": "sonnet-high"})
        done = self.box.launch("audio-engineer", terminal="t9")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f"launcher sonnet-high, asked for by this terminal: {SONNET_HIGH}", done.stderr)
        fake_hc(self.box, {"job": "J7"})  # the next dispatch has no launcher label
        self.assertEqual(self.box.launch("audio-engineer", terminal="t9").returncode, 0)
        self.assertEqual(self.box.launch("audio-engineer").returncode, 0)  # and one started outside hc
        after = self.box.files()
        self.assertEqual([l.split("|", 2)[2] for l in after.pop("launch.log").decode().splitlines()],
                         [SONNET_HIGH.split(" ", 1)[1]] + [OPUS_HIGH.split(" ", 1)[1]] * 2)
        self.assertEqual(after, before)

    def test_a_label_can_cross_to_another_wrapper_of_the_same_profile(self):
        self.installed()
        fake_hc(self.box, {"launcher": "astra-high"})
        self.assertEqual(self.box.launch("game-designer", terminal="t9").returncode, 0)
        self.assertEqual(self.box.log(), [ASTRA.replace(" ", f"|{self.box.work}|", 1)])

    def test_an_unknown_launcher_starts_nothing_and_does_not_fall_back_to_the_usual_one(self):
        self.installed()
        for label, code in (("opus-ultra", 78), ("../bin/launch", 64), ("a b", 64)):
            fake_hc(self.box, {"launcher": label})
            done = self.box.launch("audio-engineer", terminal="t9")
            self.assertEqual(done.returncode, code, label)
            self.assertIn("hivemind launch:", done.stderr)
        fake_hc(self.box, {"launcher": "opus-ultra"})
        self.assertIn("usual launcher was not used in its place", self.box.launch("audio-engineer", terminal="t9").stderr)
        self.assertEqual(self.box.log(), [])
        self.assertFalse((self.box.home / "BARE-RAN").exists())

    def test_if_hc_cannot_be_asked_nothing_starts(self):
        self.installed()
        fake_hc(self.box, None)
        done = self.box.launch("audio-engineer", terminal="t9")
        self.assertEqual(done.returncode, 70)
        self.assertIn("cannot read the labels", done.stderr)
        (self.box.shims / "hc").unlink()
        done = self.box.launch("audio-engineer", terminal="t9")
        self.assertEqual(done.returncode, 127)
        self.assertIn("hc is not on PATH", done.stderr)
        self.assertEqual(self.box.log(), [])

    def test_the_forbidden_folder_still_holds_for_a_chosen_launcher(self):
        self.installed()
        work = self.box.home / "Duel" / "project"
        work.mkdir(parents=True)
        fake_hc(self.box, {"launcher": "opus-max"})
        self.assertEqual(self.box.launch("audio-engineer", cwd=work, terminal="t9").returncode, 78)
        self.assertEqual(self.box.log(), [])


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
        self.assertIn("cp packs/gamedev/roles/gameplay-engineer.md packs/web/roles/web-engineer.md", guide)
        self.assertIn("web-engineer = opus-high", guide)
        self.assertIn(WEB_ROW, guide)
        (copy / "packs" / "web" / "roles").mkdir(parents=True)
        shutil.copy(copy / "packs" / "gamedev" / "roles" / "gameplay-engineer.md",
                    copy / "packs" / "web" / "roles" / "web-engineer.md")
        profile = copy / "profiles" / "jme.conf"
        profile.write_text(profile.read_text() + "web-engineer = opus-high\n")
        done = self.box.install("install", "--profile", "profiles/jme.conf", src=copy)
        self.assertEqual(done.returncode, 1)  # the guide's third step is not optional
        self.assertIn("role 'web-engineer' has no line", done.stderr)
        routing = copy / "routing.md"
        routing.write_text(routing.read_text().replace(LAST_ROW, LAST_ROW + "\n" + WEB_ROW))
        done = self.box.install("install", "--profile", "profiles/jme.conf", src=copy)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(self.box.command("web-engineer").endswith(OPUS_HIGH))
        self.assertIn(WEB_ROW, (self.box.data / "routing.md").read_text())


def fenced(language: str, page: str = "agent.md") -> list[str]:
    """The lines of every ```<language> block in the guide, or in another page of it."""
    lines, inside = [], False
    for line in (SRC / page).read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            inside = stripped == f"```{language}" if not inside else False
        elif inside and stripped:
            lines.append(stripped)
    return lines


class GuideTest(unittest.TestCase):
    def test_every_hc_run_in_the_guide_is_a_safe_named_dispatch(self):
        runs = [l for l in fenced("sh") + fenced("sh", "routing.md") if l.startswith("hc run")]
        self.assertGreaterEqual(len(runs), 4)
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

    def test_the_guide_says_how_a_blocked_worker_is_noticed_settled_and_checked(self):
        guide = (SRC / "agent.md").read_text()
        part = guide.split("#### A worker that stops on a permission question")[1].split("\n### ")[0]
        for needed in ("is blocked (permission)", "`--no-parent`", "`--no-notify`", "`notes = false`", "at once",
                       "`turn` 0", "exactly once", "never corrects", "not shown, or `sent: true`", "Approved is not resumed", "blind reviewer"):
            self.assertIn(needed, part)
        for line in [l for l in fenced("sh") + fenced("sh", "routing.md") if l.startswith("hc run")]:
            self.assertNotRegex(line, "--no-parent|--no-notify|--force")  # the root would never be told
        rules = guide.split("### 7.10")[1].split("\n### ")[0]
        for needed in ("binds the root as much as its workers", "one plain purpose each", "session files"):
            self.assertIn(needed, rules)

    def test_lighter_launchers_and_the_next_step_are_in_the_choosing_rule(self):
        choosing = (SRC / "routing.md").read_text().split("### Choosing")[1].split("### Launching")[0]
        for needed in (
                "knowledge or judgement but little thought",
                "`astra-low` for wording, names, renames, small edits and simple pictures",
                "`opus-low` for a review of a small change, a choice between options or a brief",
                "Skip low for handling, causes nobody knows and long work in many steps",
                "go one step up, and the log says so",
                "Claude: `haiku-high`, `sonnet-medium`, `sonnet-high`, `opus-low`, `opus-high`, `opus-max`",
                "GPT: `sol-medium`, `astra-low`, `astra-medium`, `astra-high`"):
            self.assertIn(needed, choosing)

    def test_the_routing_page_covers_each_decision_the_root_makes(self):
        routing = (SRC / "routing.md").read_text()
        for needed in (
                "## 1. Discussion or action", "A question about work is not an instruction to do it",
                "## 2. The record first", "project context index", "It is not asked again",
                "## 3. An existing worker first", "A stale ID is never authoritative", "`state` is `live`",
                "`parent` is your own address", "**Reuse it,**", "**New dispatch,**", "There is no inbox",
                "## 4. The directory", "## 5. Model and effort for this task", "The person said",
                "simplest model **and** the lowest effort", "lightest launcher that fits the job",
                "No evidence: the kind of job", "objective check starts on the smallest launcher that fits it",
                "`haiku-high`: checks, lists, links, running tests",
                "`sonnet-medium`: small changes with a known answer", "`sol-medium`", "`astra-medium`",
                "causes nobody knows", "judges by trying it: `opus-high`",
                "only after `opus-high` was `insufficient` for the job, or for unusually hard work",
                "The dispatch line gives the reason", "It does not name a model unless the person did",
                "effort before model", "--label launcher=opus-high", "There is no silent fallback",
                "`foreground.argv`", "the session must show the version you expect", "`no result: launch`",
                "An example is not evidence", "### Trials", "The same brief, base commit and gates",
                "The root cannot change the model", "it must not say that it has",
                "never edit the profile's `[roles]` for a constraint that will lift",
                "## 6. Downstream work", "nothing is updated automatically across worktrees",
                "**Defer it, explicitly:**", "## 7. Adopting it in a project", "**Not a game?**",
                "## 8. A worked scenario"):
            self.assertIn(needed, routing)
        guide = (SRC / "agent.md").read_text()
        for needed in ("**Route first.**", "`routing.md`", "--label launcher=<name>", "`--fallback-model`",
                       "`sonnet-high` or `opus-high`", "6. **Downstream.**", "7. **The outcome.**", "`source_repo`",
                       "You cannot change your own model", "context index"):
            self.assertIn(needed, guide)

    def test_a_screen_goes_from_design_to_approval_to_build_to_an_independent_check(self):
        routing = (SRC / "routing.md").read_text()
        section = routing.split("### A screen, from design to check")[1].split("\n## ")[0]
        steps = re.findall(r"^\| (\d)\. ([A-Za-z ]+) \| (.+?) \|", section, re.M)
        self.assertEqual([(n, name) for n, name, _who in steps],
                         [("1", "Design"), ("2", "Approve"), ("3", "Release"), ("4", "Build"), ("5", "Check"), ("6", "Accept")])
        who = {name: people for _n, name, people in steps}
        self.assertIn("`ui-ux-designer`", who["Design"])
        self.assertEqual((who["Approve"], who["Accept"]), ("The person", "The person"))
        self.assertIn("`gameplay-engineer`", who["Build"])
        for reviewer in ("fresh `ui-ux-designer`", "`visual-reviewer`", "`test-reviewer`"):
            self.assertIn(reviewer, who["Check"])
        for needed in ("neither designed nor built", "Nobody in this table approves their own work",
                       "needs no design job", "`[roles]` stays as it is"):
            self.assertIn(needed, section)
        build = [shlex.split(l) for l in fenced("sh", "routing.md") if l.startswith("hc run") and "launcher=opus-high" in l
                 and shlex.split(l)[-2] == "gameplay-engineer"]
        self.assertEqual(len(build), 1)  # the build runs on Opus by label, through the role that is there already
        self.assertIn("ui-ux-designer", [shlex.split(l)[-2] for l in fenced("sh", "routing.md") if l.startswith("hc run")])
        self.assertIn("No worker approves its own design", (SRC / "agent.md").read_text())

    def test_the_four_verdicts_mean_what_the_routing_page_says(self):
        routing = (SRC / "routing.md").read_text()
        verdicts = re.findall(r"^\| `([a-z ]+)` \| ", routing, re.M)
        self.assertEqual(verdicts, ["passed", "insufficient", "excessive", "no result"])
        outcomes = (SRC / "model-outcomes.md").read_text()
        entry = re.compile(r"- \*\*.+?\*\* · .+? · [a-z-]+ · [a-z0-9-]+: .+? · (?:gates: .+?|same gates)"
                           r"(?: · retries \d+)?(?: · [^·*]+)? · \*\*(.+?)\*\*: .+\. \*Evidence:\* .+")
        shown = [entry.fullmatch(l.strip()) for l in outcomes.splitlines() if l.strip().startswith("- **") and "·" in l and "<" not in l]
        self.assertGreaterEqual(len(shown), 4)
        self.assertTrue(all(shown), "an outcome line is not in the format the page gives")
        self.assertEqual({m.group(1) for m in shown}, set(verdicts))  # one example of each, and no fifth word
        for needed in ("They are made up, and they are not evidence", "nothing is collected automatically",
                       "needs a simpler launcher that passed the same gates", "## Entries"):
            self.assertIn(needed, outcomes)
        logged = [l for l in fenced("text", "routing.md") if " outcome · " in l]
        self.assertTrue(logged and all(re.search(r" · (passed|insufficient|excessive|no result): ", l) for l in logged))

    def test_the_example_index_has_subjects_records_and_downstream_for_a_game_and_for_another_project(self):
        example = (SRC / "examples" / "project-context.md").read_text()
        for needed in ("## Subjects", "| Subject | Read first | Decisions | Earlier work | Paths | Usual role |",
                       "audio-engineer", "web-engineer", "## Where this run's records are", "**Run log:**",
                       "## Downstream: when this changes, these need a look", "The model viewer", "wheel checks",
                       "No worker edits a consumer outside its own scope"):
            self.assertIn(needed, example)
        roles = set(re.findall(r"\| ([a-z-]+) \|$", example, re.M))
        self.assertTrue(roles and roles <= set(ROLES) | {"web-engineer"}, roles)


class DownstreamCheckTest(unittest.TestCase):
    """The root compares what really changed with the project's downstream table, whatever the producer reported."""

    def section(self) -> str:
        return (SRC / "routing.md").read_text().split("### The root checks for itself")[1].split("\n### ")[0]

    def test_a_trial_reported_as_none_on_a_branch_older_than_the_table_is_still_found(self):
        root = Path(os.path.realpath(tempfile.mkdtemp(prefix="gd")))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        env = {"HOME": str(root), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1"}

        def git(folder: Path, *args: str) -> str:
            done = subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                                  env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout.strip()

        def write(path: Path, text: str) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

        project, trial = root / "project", root / "j17-nettle-trial"
        project.mkdir()
        git(project, "init", "-q", "-b", "main")
        write(project / "art/nettle/model.txt", "approved")
        git(project, "add", ".")
        git(project, "commit", "-qm", "base")
        base = git(project, "rev-parse", "HEAD")
        git(project, "worktree", "add", "-q", "-b", "j17-nettle-trial", str(trial), base)
        write(project / "docs/project-context.md", (SRC / "examples" / "project-context.md").read_text())
        git(project, "add", ".")
        git(project, "commit", "-qm", "the index, after the trial had started")
        write(trial / "art/nettle/trial-b/model.txt", "trial")
        write(trial / "docs/notes.md", "Downstream: none listed, an isolated trial")  # what the producer says
        git(trial, "add", ".")
        git(trial, "commit", "-qm", "trial")
        write(trial / "art/nettle/trial-b/paint.txt", "left uncommitted")

        self.assertFalse((trial / "docs/project-context.md").exists())  # the worktree itself has no table
        commands = [l for l in fenced("sh", "routing.md") if l.startswith("git -C") and "worktree list" not in l]
        self.assertEqual(len(commands), 3)
        printed = []
        for command in commands:  # as the page gives them, with this project's folders and commits
            for old, new in (("/path/to/worktrees/j17-nettle-trial", str(trial)), ("/path/to/project", str(project)),
                             ("1a2b3c4", base), ("56d890f", git(trial, "rev-parse", "HEAD"))):
                command = command.replace(old, new)
            done = subprocess.run(["sh", "-c", command], env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 0, done.stderr)
            printed.append(done.stdout)
        changed = printed[0].split() + [line[3:] for line in printed[1].splitlines()]
        self.assertEqual(changed, ["art/nettle/trial-b/model.txt", "docs/notes.md", "art/nettle/trial-b/paint.txt"])
        table = re.findall(r"^\| ([^|]+) \| ([^|]+) \| [^|]+ \| `([^`|]+)` \|$", printed[2].split("## Downstream")[1], re.M)
        found = {(path, consumer) for path in changed for when, consumer, _paths in table
                 for area in re.findall(r"`([^`]+/)`", when) if re.match(re.sub(r"<[^>]+>", "[^/]+", area), path)}
        self.assertEqual(found, {(path, "The model viewer") for path in changed if path.startswith("art/")})

    def test_the_root_needs_evidence_and_a_log_line_for_each_consumer_before_closing(self):
        section = self.section()
        for needed in ("even when the producer reports none", "A trial counts", "beside the approved one, never in its place",
                       "No table in that worktree?", "named sibling", "only read it", "never write `none`", "Open the consumer",
                       "Before you close the worker"):
            self.assertIn(needed, section)
        lines = [l for l in fenced("text", "routing.md") if re.match(r"J\d+ downstream · ", l)]
        checked = [l for l in lines if " · checked " in l]
        self.assertGreaterEqual(len(checked), 2)  # one with a match, one without
        for line in checked:
            self.assertRegex(line, r"checked \d+ changed paths? at [0-9a-f]{7} against \S+ at [0-9a-f]{7} · (no match|\d+ match)")
        self.assertTrue(any("→" in l and "trial" in l and "dispatched" in l for l in lines))
        self.assertTrue(any("deferred" in l for l in lines))
        guide = (SRC / "agent.md").read_text()
        self.assertIn("whatever the handoff says", guide.split("### 7.14")[1].split("\n### ")[0])
        self.assertIn("downstream", guide.split("### 7.16")[1].split("\n## ")[0])

    def test_the_producer_names_every_artifact_and_the_table_it_checked(self):
        line = next(l for l in (SRC / "skills" / "handoff" / "SKILL.md").read_text().splitlines() if l.startswith("- **Downstream:**"))
        for needed in ("trials and drafts included", "which table you checked", "no table found"):
            self.assertIn(needed, line)
        self.assertIn("trials and drafts included", (SRC / "protocol" / "worker.md").read_text())
        self.assertNotIn("downstream", (SRC / "protocol" / "blind.md").read_text().lower())


class ResultsCase(unittest.TestCase):
    """The guide's own command, run as written on small logs, because that command is what a root goes by after it lost its context."""

    def setUp(self):
        self.project = Path(tempfile.mkdtemp(prefix="gd"))
        self.addCleanup(shutil.rmtree, self.project, ignore_errors=True)
        self.runs = self.project / "docs" / "runs"
        self.runs.mkdir(parents=True)
        self.command = re.search(r"```sh\n(awk .+?)```", (SRC / "agent.md").read_text(), re.S).group(1)

    def log(self, date: str, *lines: str) -> None:
        with (self.runs / f"worker-log-{date}.md").open("a") as log:
            log.write("".join(line + "\n" for line in lines))

    def missing(self) -> list[str]:
        before = {p.name: p.read_bytes() for p in self.runs.iterdir()}
        done = subprocess.run(["sh", "-c", self.command], cwd=self.project, capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual({p.name: p.read_bytes() for p in self.runs.iterdir()}, before)  # it only reads
        return done.stdout.splitlines()

    def keys(self) -> list[str]:
        """PENDING J3 r1, UNREAD J3 r1, or NO RESULT J5: what is outstanding, without the log line it quotes."""
        return [re.match(r"(PENDING|UNREAD|NO RESULT) \S+: (J\d+(?: r\d+)?)", line).expand(r"\1 \2") for line in self.missing()]


class ResultsTest(ResultsCase):
    """What finished reaches the person, and is listed until the person says it is read, on the logs of the worked example and on small ones."""

    def test_the_worked_example_is_what_the_command_really_prints(self):
        text = (SRC / "examples" / "what-finished.md").read_text()
        logs = re.findall(r"`docs/runs/worker-log-([0-9-]+)\.md`:\n\n```text\n(.+?)```", text, re.S)
        self.assertEqual([date for date, _ in logs], ["2026-12-27", "2026-12-28", "2026-12-28", "2026-12-28", "2026-12-28"])
        for date, lines in logs[:2]:
            self.log(date, *lines.splitlines())
        printed = re.search(r"prints:\n\n```text\n(.+?)```", text, re.S).group(1).splitlines()
        self.assertEqual(self.missing(), printed)
        self.assertEqual(self.keys(), ["NO RESULT J5", "PENDING J3 r2", "PENDING J8 r1", "UNREAD J3 r1"])
        self.log(logs[2][0], *logs[2][1].splitlines())  # the dropped result is written down, still not reported
        self.assertEqual(self.keys(), ["PENDING J3 r2", "PENDING J5 r1", "PENDING J8 r1", "UNREAD J3 r1"])
        self.log(logs[3][0], *logs[3][1].splitlines())  # the message is posted, and only then the reported lines
        self.assertEqual(self.keys(), ["UNREAD J3 r1", "UNREAD J3 r2", "UNREAD J5 r1", "UNREAD J8 r1"])
        self.log(logs[4][0], *logs[4][1].splitlines())  # "read J3, J5": the latest of J3, and nothing that was not named
        self.assertEqual(self.keys(), ["UNREAD J3 r1", "UNREAD J8 r1"])
        said = " ".join(l[1:].strip() for l in text.splitlines() if l.startswith(">"))
        for needed in ("1. ", "2. ", "3. ", "J3 r2", "J5 r1", "J8 r1", "**Unread:** J3 r1", "Still open", "P4", "D6", "27 December", "worker-log-2026-12-27.md"):
            self.assertIn(needed, said)
        self.assertLess(text.index("> 1. "), text.index("J3 r2 reported"))

    def test_a_result_stays_pending_after_its_terminal_is_closed_and_the_date_has_changed(self):
        self.log("2026-12-27", "J3 handoff · commit 9f8e7d6", "J3 r1 result · stage: branch · what: lamps", "J3 closed · t4d removed")
        self.log("2026-12-28", "J9 dispatched · j9-other (t8a)")
        self.assertEqual(self.keys(), ["PENDING J3 r1"])
        self.assertIn("docs/runs/worker-log-2026-12-27.md", self.missing()[0])

    def test_a_job_closed_or_handed_off_without_a_result_line_is_found(self):
        self.log("2026-12-27", "J3 handoff · commit 9f8e7d6", "J3 closed · t4d removed", "J4 closed · t4e removed")
        self.assertEqual(self.keys(), ["NO RESULT J3", "NO RESULT J4"])
        self.log("2026-12-28", "J4 no result · test review, part of J3 r1", "J3 r1 result · stage: branch · what: lamps")
        self.assertEqual(self.keys(), ["PENDING J3 r1"])

    def read(self, key: str, words: str, who: str = "the person") -> str:
        return f'{key} read · "{words}" ({who}, 29 Dec 08:30)'

    def test_a_reported_result_is_listed_as_unread_on_every_date_until_the_person_says_it_is_read(self):
        self.log("2026-12-27", "J3 handoff · commit 9f8e7d6", "J3 r1 result · stage: branch · what: lamps")
        self.log("2026-12-28", "J3 r1 reported · 28 Dec 09:10", "J3 closed · t4d removed")
        self.log("2026-12-29", "J9 dispatched · j9-other (t8a)")
        for _ in range(2):  # a compaction or a new root changes nothing: the logs are all there is
            self.assertEqual(self.keys(), ["UNREAD J3 r1"])
        self.log("2026-12-29", self.read("J3 r1", "read J3"))
        self.assertEqual(self.keys(), [])
        self.log("2026-12-30", self.read("J3 r1", "read J3"))  # said twice
        self.assertEqual(self.keys(), [])
        self.log("2026-12-30", "J30 r1 result · stage: built · what: another job whose ID only starts the same")
        self.assertEqual(self.keys(), ["PENDING J30 r1"])

    def test_only_the_persons_own_quoted_words_mark_a_result_read(self):
        self.log("2026-12-28", "J3 r1 result · stage: branch · what: lamps · needs you: P1", "J3 r1 reported · 28 Dec 09:10")
        for line in ("J3 r1 read · 28 Dec", "J3 r1 read · the person has seen it", self.read("J3 r1", "read J3", "the root"),
                     self.read("J3 r1", "read J3", "j3-nettle-lamps"), 'J3 read · "read J3" (the person, 28 Dec)',
                     'P1 decided · "yes, join it" (the person, 28 Dec)', 'J3 approved · "looks good" (the person, 28 Dec)',
                     "J3 closed · t4d removed"):
            self.log("2026-12-28", line)
            self.assertEqual(self.keys(), ["UNREAD J3 r1"], line)

    def test_a_result_the_person_was_not_shown_cannot_be_marked_read(self):
        self.log("2026-12-28", "J3 r1 result · stage: branch · what: lamps", self.read("J3 r1", "read J3"))
        self.assertEqual(self.keys(), ["PENDING J3 r1"])
        self.log("2026-12-28", "J3 r1 reported · 28 Dec 09:10")  # shown only after those words
        self.assertEqual(self.keys(), ["UNREAD J3 r1"])

    def test_reading_one_result_leaves_the_other_results_of_the_same_job_alone(self):
        self.log("2026-12-27", "J3 handoff · partly done", "J3 r1 result · stage: partial · what: front lamps", "J3 r1 reported · 27 Dec 18:05",
                 self.read("J3 r1", "read J3"))
        self.assertEqual(self.keys(), [])
        self.log("2026-12-28", "J3 handoff · commit 7c6b5a4", "J3 closed · t4d removed")  # the second result was dropped
        self.assertEqual(self.keys(), ["NO RESULT J3"])
        self.log("2026-12-28", "J3 r2 result · stage: branch · what: rear lamps, the rest of r1")
        self.assertEqual(self.keys(), ["PENDING J3 r2"])
        self.log("2026-12-28", "J3 r2 reported · 28 Dec 11:00", "J3 r3 result · stage: integrated · what: joined to main")
        self.assertEqual(self.keys(), ["PENDING J3 r3", "UNREAD J3 r2"])
        self.log("2026-12-28", self.read("J3 r2", "read J3"))  # the latest shown was r2: r3 is not touched
        self.assertEqual(self.keys(), ["PENDING J3 r3"])

    def test_older_reported_entries_are_listed_whatever_follows_the_word(self):
        self.log("2026-12-26", "J2 r1 result · stage: partial · what: a trial", "J2 r1 reported · retrospective · previously posted in this conversation",
                 "J4 r1 reported · 26 Dec")  # and one whose result line was never written
        self.assertEqual(self.keys(), ["NO RESULT J4 r1", "UNREAD J2 r1"])

    def test_every_result_line_shown_has_every_field_and_a_real_stage(self):
        shown = [l for page in ("agent.md", "examples/what-finished.md") for l in fenced("text", page)
                 if re.match(r"J\d+ r\d+ result · ", l)]
        self.assertGreaterEqual(len(shown), 5)
        for line in shown:
            fields = dict(part.split(": ", 1) for part in line.split(" · ")[1:])
            self.assertIn(list(fields), (["stage", "what", "see", "needs you", "next"], ["stage", "what", "see", "needs you", "next", "subject", "tell"]), line)
            self.assertIn(fields["stage"].split(" ")[0].rstrip(","), ("partial", "branch", "integrated", "built", "live"), line)

    def test_what_the_person_is_to_open_or_run_is_one_full_path_or_one_full_command(self):
        shown = [line for page in ("agent.md", "examples/what-finished.md", "examples/coordinator.md", "examples/guided-review.md")
                 for line in fenced("text", page) if re.search(r"J\d+ r\d+ result · .* · tell: (ready|decide)\b", line)]
        self.assertGreaterEqual(len(shown), 6)
        for line in shown:
            see = re.search(r" · see: (.+?) · ", line)[1]
            self.assertRegex(see, r"^/path/to/\S+$|^\S+ .*\(keys: .+\)$", line)  # one path that opens from anywhere, or a command with its keys
        guide = (SRC / "agent.md").read_text()
        for where, text in (("7.9", guide.split("### 7.9 ")[1].split("\n### ")[0]), ("handoff", (SRC / "skills" / "handoff" / "SKILL.md").read_text())):
            for needed in ("**one** full command or **one** full path", "a run that worked from a fresh shell", "with its keys", "absolute"):
                self.assertIn(needed, text, where)
        for text in (guide.split("### 7.14 ")[1].split("\n### ")[0], (SRC / "skills" / "coordinate" / "SKILL.md").read_text().split("## A handoff")[1]):
            self.assertRegex(text, r"path (is absolute and )?exists")

    def test_the_rule_is_where_the_root_meets_it(self):
        guide = (SRC / "agent.md").read_text()
        rule = guide.split("#### Results: what the person is told")[1].split("\n### ")[0]
        for needed in ("Before you close a worker", "until a `reported` line", "Post first, then write `reported`",
                       "stays **unread**", "Only their own words count", "the latest result of that job you had posted", "Read is not approved, and approved is not read", "If it was already read", "mark nothing", "Finish the discussion first", "in one message",
                       "Do not ask the person to confirm", "Still open", "every dated log", "no inbox"):
            self.assertIn(needed, rule)
        part = lambda title: guide.split(f"### {title}")[1].split("\n### ")[0]
        self.assertIn("`result` line", part("7.16 Closing workers"))
        self.assertIn("Catch the person up", part("7.12 Starting again"))
        self.assertIn("post it here", guide.split("## 6. Starting a root")[1].split("\n## ")[0])
        discussion = (SRC / "routing.md").read_text().split("## 1. Discussion or action")[1].split("\n## ")[0]
        self.assertIn("What finished since I was away?", discussion)
        self.assertIn("**In plain words:**", (SRC / "skills" / "handoff" / "SKILL.md").read_text())
        self.assertIn("until the person says it is read", (SRC / "install.py").read_text().replace("\n", " "))


class CardsTest(ResultsCase):
    """The person follows subjects, not jobs: a routine result is kept in the log and never waits for them, and what does wait
    names its card. Logs from before this rule mean what they always did."""

    RESULT = "J3 r1 result · stage: branch · what: lamps · see: compare_4.png · needs you: {} · next: join it"

    def test_a_routine_result_never_waits_for_the_person_and_its_job_is_still_owed_a_result(self):
        self.log("2026-12-28", "J4 handoff · commit 1a2b3c4 · lessons used: none", "J4 closed · t4e removed")
        self.assertEqual(self.keys(), ["NO RESULT J4"])  # quiet for the person is not quiet for the root
        self.log("2026-12-28", "J4 r1 result · stage: branch · what: the viewer lists the trial · see: 1a2b3c4 · needs you: nothing · next: nothing · subject: Nettle · tell: history")
        self.assertEqual(self.missing(), [])

    def test_everything_but_history_waits_and_says_which_card_and_why(self):
        for number, word in enumerate(("decide", "ready", "issue", "blocked"), 1):
            self.log("2026-12-28", f"J{number} r1 result · stage: branch · what: lamps · subject: Nettle rally · tell: {word}")
            self.assertTrue(self.missing()[-1].endswith(f"  [Nettle rally, {word}]"), self.missing())
        self.log("2026-12-28", "J5 r1 result · stage: branch · what: lamps · tell: histroy")
        self.assertIn("PENDING J5 r1", self.keys())  # a slip of the pen is shown, never lost

    def test_a_later_line_moves_a_result_and_the_result_line_stays_as_it_was(self):
        self.log("2026-12-28", self.RESULT.format("nothing"), "J3 r1 reported · 28 Dec 09:10")
        before = self.missing()
        self.log("2026-12-29", "J3 subject · Nettle")
        self.assertEqual(self.missing(), [before[0] + "  [Nettle]"])
        self.log("2026-12-29", "J3 r1 tell · history · superseded by J8 r1")
        self.assertEqual(self.missing(), [])
        self.log("2026-12-30", "J3 r1 tell · issue · the lamps vanish in fog")
        self.assertEqual(self.missing(), [before[0] + "  [Nettle, issue]"])

    def test_moving_one_result_leaves_the_others_on_its_card_waiting(self):
        self.log("2026-12-28", "J3 subject · Nettle", self.RESULT.format("D2, the amber band") + " · tell: decide", "J3 r1 reported · 28 Dec 09:10",
                 "J8 r1 result · stage: built · what: the Nettle can be driven · subject: Nettle · tell: ready",
                 "J9 r1 result · stage: branch · what: a blind look · subject: Nettle · tell: history")
        self.assertEqual(self.keys(), ["PENDING J8 r1", "UNREAD J3 r1"])  # the open decision outlives the newer result
        self.log("2026-12-28", "J8 r1 reported · 28 Dec 10:00", 'J8 r1 read · "read J8" (the person, 28 Dec 10:05)')
        self.assertEqual(self.keys(), ["UNREAD J3 r1"])

    def test_an_answer_settles_what_it_answers_and_nothing_the_person_was_not_shown(self):
        answer = '{} decision · "keep the amber band" (the person, 28 Dec 18:20)'
        self.log("2026-12-28", "J3 r1 result · stage: partial · what: front", "J3 r1 reported · 28 Dec 09:10", "J3 r2 result · stage: branch · what: rear",
                 "J3 r2 reported · 28 Dec 10:10", "J30 r1 result · stage: branch · what: menus", "J30 r1 reported · 28 Dec 10:10", answer.format("J3 r1"))
        self.assertEqual(self.keys(), ["UNREAD J3 r2", "UNREAD J30 r1"])  # it names a result: the other question stays open
        self.log("2026-12-28", "J3 r3 result · stage: built · what: both", answer.format("J3"))
        self.assertEqual(self.keys(), ["PENDING J3 r3", "UNREAD J30 r1"])  # it names the job: what was shown is settled, r3 was not shown
        self.log("2026-12-28", "J3 r3 reported · 28 Dec 19:00")
        self.assertEqual(self.keys(), ["UNREAD J3 r3", "UNREAD J30 r1"])  # and those words were no answer to it
        self.log("2026-12-29", "J3 r2 tell · decide · P2 is still open")
        self.assertEqual(self.keys(), ["UNREAD J3 r2", "UNREAD J3 r3", "UNREAD J30 r1"])

    def test_news_about_something_the_person_read_waits_for_them_again(self):
        self.log("2026-12-28", self.RESULT.format("nothing") + " · subject: Nettle · tell: ready", "J3 r1 reported · 28 Dec 09:10", 'J3 r1 read · "read J3" (the person, 28 Dec 09:20)')
        self.assertEqual(self.keys(), [])
        self.log("2026-12-29", "J3 r1 tell · history · superseded by J8 r1")
        self.assertEqual(self.keys(), [])  # being history is not news
        self.log("2026-12-29", "J3 r1 tell · issue · the lamps vanish in fog, found by J9")
        self.assertEqual(self.keys(), ["UNREAD J3 r1"])
        self.assertTrue(self.missing()[0].endswith("  [Nettle, issue]"))
        self.log("2026-12-29", 'J3 r1 read · "read J3" (the person, 29 Dec 09:20)')
        self.assertEqual(self.keys(), [])

    def test_a_log_from_before_cards_prints_exactly_what_it_did(self):
        self.log("2026-12-27", self.RESULT.format("nothing"), "J3 r1 reported · 27 Dec 18:05", "J5 handoff · commit 5e6f7a8")
        self.log("2026-12-28", "J8 r1 result · stage: live · what: tell: history is a word in here, and so is subject: menus")
        name = "docs/runs/worker-log-2026-12-2"
        self.assertEqual(self.missing(), [
            f"NO RESULT {name}7.md: J5 handoff · commit 5e6f7a8",
            f"PENDING {name}8.md: J8 r1 result · stage: live · what: tell: history is a word in here, and so is subject: menus",
            f"UNREAD {name}7.md: " + self.RESULT.format("nothing")])

    def test_the_rule_is_where_the_root_meets_it(self):
        guide = (SRC / "agent.md").read_text()
        rule = guide.split("#### Cards: what the person sees")[1].split("\n### ")[0]
        self.assertEqual(re.findall(r"^\| `([a-z]+)` \|", rule, re.M), ["decide", "ready", "issue", "blocked", "history"])
        for needed in ("one card", "Quiet is not unreviewed", "Never `history` for", "superseded by", "A tick is not a decision",
                       "stays on the card", "a run log of their own", "free in both logs", "over that folder too", "`J3 r2 decision · …`", "Never edit", "before this rule"):
            self.assertIn(needed, rule)
        self.assertIn("one card for each subject", guide.split("## 6. Starting a root")[1].split("\n## ")[0])
        routing = (SRC / "routing.md").read_text()
        self.assertIn("read Nettle", routing.split("## 1. Discussion or action")[1].split("\n## ")[0])
        downstream = routing.split("## 6. Downstream work")[1].split("\n### ")[0]
        self.assertIn("same card", downstream)
        self.assertIn("`tell`", (SRC / "skills" / "handoff" / "SKILL.md").read_text())
        self.assertIn("one card for each subject", (SRC / "install.py").read_text().replace("\n", " "))

    def test_the_worked_day_with_cards_is_what_the_command_really_prints(self):
        text = (SRC / "examples" / "what-finished.md").read_text()
        before, day = text.split("## 6. The next day, with cards")
        for date, lines in re.findall(r"`docs/runs/worker-log-([0-9-]+)\.md`:\n\n```text\n(.+?)```", before, re.S):
            self.log(date, *lines.splitlines())
        logged, printed, answered = re.findall(r"```text\n(.+?)```", day, re.S)
        self.log("2026-12-29", *logged.splitlines())
        self.assertEqual(self.missing(), printed.splitlines())
        self.log("2026-12-29", *answered.splitlines())
        self.assertEqual(self.keys(), ["UNREAD J8 r1", "UNREAD J12 r1"])  # "read Nettle" is every posted result of that card, and only those

    def test_every_new_result_line_shown_names_its_card_and_a_known_word(self):
        shown = [l for page in ("agent.md", "examples/what-finished.md") for l in fenced("text", page) if l.startswith("J") and " · tell: " in l]
        self.assertGreaterEqual(len(shown), 3)
        for line in shown:
            self.assertRegex(line, r" · subject: [^·]+ · tell: (decide|ready|issue|blocked|history)$")
        self.assertEqual({l.rsplit(" ", 1)[1] for l in shown} & {"history"}, {"history"})  # a quiet one is shown too


class HcCase(unittest.TestCase):
    """The real hc, in a private session with its own folders. Never the user's core."""
    zshrc = FAKE_ZSHRC

    @classmethod
    def setUpClass(cls):
        cls.box = Sandbox(cls.zshrc, path=os.environ["PATH"])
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

    @classmethod
    def started(cls, *args: str) -> dict:
        done = cls.hc("run", "--bg", "--no-parent", *args)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    @classmethod
    def got(cls, terminal: str) -> dict:
        return json.loads(cls.hc("get", terminal).stdout)


@unittest.skipUnless(shutil.which("hc") and shutil.which("zsh"), "hc and zsh are needed")
class HcTest(HcCase):
    def test_hc_itself_lists_the_twelve_roles_with_their_commands(self):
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
        for line in [l for l in fenced("sh") + fenced("sh", "routing.md") if l.startswith("hc ")]:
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
        before = len(self.box.log())
        for name, role in (("j1-car", "vehicle-artist"), ("j2-sim", "simulation-engineer")):
            done = self.hc("run", "--bg", "--no-parent", "--name", name, "--label", "job=J1",
                           "--cwd", str(self.box.work), role, "J1. Mock task. Report with hc send t0.")
            started = json.loads(done.stdout)
            self.assertEqual((started["name"], started["template"]), (name, role), done.stderr)
            self.assertEqual(json.loads(self.hc("wait", name, "--timeout", "30").stdout)["exit_code"], 0)
        self.assertEqual(self.box.log()[before:], [f"codexjj|{self.box.work}|{ASTRA.split(' ', 1)[1]}",
                                                   f"claudejj|{self.box.work}|{OPUS_HIGH.split(' ', 1)[1]}"])

    def test_a_launcher_label_on_hc_run_reaches_the_launcher_and_only_that_terminal(self):
        before = len(self.box.log())
        installed = lambda: {n: c for n, c in self.box.files().items() if n.startswith((".config/", ".local/"))}
        files = installed()
        one = self.started("--name", "j6-loops", "--label", "job=J6", "--label", "launcher=sonnet-high",
                           "--cwd", str(self.box.work), "audio-engineer", "J6. Mock task. Report with hc send t0.")
        self.assertEqual(json.loads(self.hc("wait", "j6-loops", "--timeout", "30").stdout)["exit_code"], 0)
        asked = self.got(one["address"])
        self.assertEqual((asked["labels"]["launcher"], asked["template"]), ("sonnet-high", "audio-engineer"))
        self.assertIn(f"launcher sonnet-high, asked for by this terminal: {SONNET_HIGH}", self.hc("read", "j6-loops").stdout)
        self.started("--name", "j7-usual", "--label", "job=J7", "--cwd", str(self.box.work), "audio-engineer", "J7. Mock task.")
        self.assertEqual(json.loads(self.hc("wait", "j7-usual", "--timeout", "30").stdout)["exit_code"], 0)
        self.started("--name", "j8-typo", "--label", "launcher=opus-hgih", "--cwd", str(self.box.work),
                     "audio-engineer", "J8. Mock task.")
        self.assertEqual(json.loads(self.hc("wait", "j8-typo", "--timeout", "30").stdout)["exit_code"], 78)
        self.assertIn("usual launcher was not used in its place", self.hc("read", "j8-typo").stdout)
        self.assertEqual(self.box.log()[before:], [f"claudejj|{self.box.work}|{SONNET_HIGH.split(' ', 1)[1]}",
                                                   f"claudejj|{self.box.work}|{OPUS_HIGH.split(' ', 1)[1]}"])
        self.assertEqual(installed(), files)  # nothing installed was rewritten


STAND_IN = r"""
import json, os, sys, termios, tty
out = os.path.join(os.environ["HOME"], "got-" + os.path.basename(os.getcwd()) + ".jsonl")
def say(text): sys.stdout.write(text); sys.stdout.flush()
def status(words): say("\x1b]7501;state=" + words + ":app=stand-in\x1b\\")
def key(): return os.read(0, 1)
def ask():
    say("May I? (y)\r\n"); status("blocked:kind=permission")
    while key() != b"y": pass
    say("allowed\r\n")
tty.setraw(0); say("\x1b[?2004h")
if os.path.exists("asks-first"): ask()
status("idle"); say("ready> ")
got = b""
while True:
    got += key()
    if got == b"b": got = b""; ask(); status("working")        # a permission question in the middle of the job
    elif got == b"d": got = b""; status("done"); say("ready> ")  # the turn ends
    elif got.endswith(b"\r") and (b"\x1b[200~" not in got or b"\x1b[201~" in got):
        text = got.replace(b"\x1b[200~", b"").replace(b"\x1b[201~", b"").decode().strip(); got = b""
        if text:
            with open(out, "a") as log: log.write(json.dumps(text) + "\n")
            status("working"); say("\r\non it\r\n")
"""


@unittest.skipUnless(shutil.which("hc") and shutil.which("zsh"), "hc and zsh are needed")
class BlockedLaunchTest(HcCase):
    """A worker that stops on a permission question, with the real hc and a stand-in agent that reports its status
    the way agent programs do. `hc keys` here is the person's hand at the keyboard: a root never does that."""
    zshrc = "codexjj() { claudejj }\nclaudejj() { %s \"$HOME/stand-in.py\" }\n" % shlex.quote(sys.executable)
    task = "J3. Goal: the rear lamps, \"as the sheet\". Report with hc send t1."

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.box.home / "stand-in.py").write_text(STAND_IN)
        (cls.box.work / "root").mkdir()
        cls.root = cls.started("--name", "root", "--cwd", str(cls.box.work / "root"),
                               sys.executable, str(cls.box.home / "stand-in.py"))["address"]

    def dispatch(self, name: str, role: str, asks_first: bool, task: str | None = None) -> dict:
        folder = self.box.work / name
        folder.mkdir()
        if asks_first:
            (folder / "asks-first").touch()
        self.addCleanup(self.hc, "kill", name)
        done = self.hc("run", "--bg", "--parent", "root", "--name", name, "--cwd", str(folder), role, task or self.task)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def inbox(self, name: str) -> list[str]:
        path = self.box.home / f"got-{name}.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def until(self, check, what: str) -> None:
        for _ in range(75):
            if check():
                return
            time.sleep(0.2)
        self.fail(f"never happened: {what}")

    def status(self, name: str) -> str:
        return (self.got(name).get("status") or {}).get("state", "")

    def root_was_told(self, address: str, name: str) -> None:
        self.until(lambda: any(f"{address} {name} is blocked (permission)" in m for m in self.inbox("root")), "hc's note to the root")

    def recover(self, name: str, role: str, task: str) -> subprocess.CompletedProcess:
        """The guide's two commands as written, with this worker's name and role, and the brief added between them."""
        lines = fenced("sh")
        cut = next(l for l in lines if l.startswith("sed ")).replace("vehicle-artist", role)
        send = next(l for l in lines if l.startswith("hc send --if idle")).replace("j3-nettle-lamps", name)
        run = lambda line: subprocess.run(["sh", "-c", line], cwd=self.box.root, env=self.box.env, capture_output=True,
                                          text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(run(cut).returncode, 0)
        with (self.box.root / "j3-first-message.md").open("a") as message:
            message.write("\n" + task + "\n")
        return run(send)

    def test_a_task_that_never_arrived_is_sent_once_with_its_role(self):
        started = self.dispatch("j3-lamps", "vehicle-artist", asks_first=True)
        self.assertFalse(started["first_message"]["sent"])  # the run output already says so
        self.root_was_told(started["address"], "j3-lamps")  # and the worker sent nothing itself
        self.assertEqual(self.recover("j3-lamps", "vehicle-artist", self.task).returncode, 9)  # blocked: nothing is typed
        self.hc("keys", "j3-lamps", "y")
        self.until(lambda: self.status("j3-lamps") == "idle", "idle after the answer")
        seen = self.got("j3-lamps")
        self.assertEqual((seen["first_message"]["sent"], seen["turn"], self.inbox("j3-lamps")), (False, 0, []))  # approved is not resumed

        self.assertEqual(self.recover("j3-lamps", "vehicle-artist", self.task).returncode, 0)
        self.until(lambda: self.status("j3-lamps") == "working", "working on the brief")
        self.dispatch("j4-usual", "vehicle-artist", asks_first=False)  # what hc sends when nothing is in the way
        self.until(lambda: self.inbox("j4-usual"), "the usual first message")
        clean = lambda text: re.sub(r"\s+", " ", text)
        self.assertEqual([clean(m) for m in self.inbox("j3-lamps")],
                         [clean(re.sub(r"^<hc [^>]*>|</hc>$", "", m)) for m in self.inbox("j4-usual")])

        self.assertEqual(self.recover("j3-lamps", "vehicle-artist", self.task).returncode, 10)  # working: nothing is typed
        self.hc("keys", "j3-lamps", "d")
        self.until(lambda: self.got("j3-lamps")["turn"] >= 1, "the end of the turn")
        self.assertFalse(self.got("j3-lamps")["first_message"]["sent"])  # hc never corrects this, so turn is what tells
        self.assertEqual(len(self.inbox("j3-lamps")), 1)

    def test_a_task_that_did_arrive_is_not_sent_again_after_a_question_in_the_middle(self):
        started = self.dispatch("j5-menu", "gameplay-engineer", asks_first=False)
        self.assertTrue(started["first_message"]["sent"])
        self.until(lambda: self.status("j5-menu") == "working", "working")
        self.hc("keys", "j5-menu", "b")
        self.root_was_told(started["address"], "j5-menu")
        self.hc("keys", "j5-menu", "y")
        self.until(lambda: self.status("j5-menu") == "working", "working again")
        seen = self.got("j5-menu")
        self.assertNotIn("first_message", seen)  # hc get shows it only for a task that did not arrive
        self.assertGreaterEqual(seen["turn"], 1)
        self.assertEqual(self.recover("j5-menu", "gameplay-engineer", self.task).returncode, 10)
        self.assertEqual(len(self.inbox("j5-menu")), 1)

    def test_a_blind_reviewer_gets_its_role_and_question_and_no_word_about_the_delay(self):
        question = "Image: /x/pair-1.png. List every visible difference. Report with hc send t1."
        self.dispatch("j6-blind", "visual-reviewer", asks_first=True, task=question)
        self.hc("keys", "j6-blind", "y")
        self.until(lambda: self.status("j6-blind") == "idle", "idle after the answer")
        self.assertEqual(self.recover("j6-blind", "visual-reviewer", question).returncode, 0)
        self.until(lambda: self.inbox("j6-blind"), "the question")
        body = (self.box.templates / "visual-reviewer.md").read_text().split("\n---\n", 1)[1]
        self.assertEqual(self.inbox("j6-blind")[0].split(), (body + question).split())


@unittest.skipUnless(shutil.which("hc") and shutil.which("zsh"), "hc and zsh are needed")
class RoutingScenarioTest(HcCase):
    """Section 8 of routing.md against the real hc: what a root may trust before it reuses or dispatches."""
    zshrc = 'claudejj() { print -r -- "claudejj|$PWD|$*" >> "$HOME/launch.log"; sleep 300 }\n'

    def worker(self, *args: str) -> dict:
        """A stand-in worker that stays alive. It is started by the audio-engineer template's own command and
        not by the template's name, because hc waits a minute for a template's program to say it is ready,
        and a stand-in never does. The launcher, its label and hc's own records are the real ones."""
        return self.started(*args, "sh", "-c", self.box.command("audio-engineer"))

    def launched(self, count: int) -> list[str]:
        for _ in range(150):  # the wrappers start in their own time
            if len(self.box.log()) >= count:
                break
            time.sleep(0.2)
        return self.box.log()

    def live(self, job: str, *more: str) -> list[dict]:
        return json.loads(self.hc("ls", *more, "--label", f"job={job}").stdout)["terminals"]

    def test_reuse_the_live_worker_distrust_the_stale_id_and_choose_a_launcher_for_the_new_job(self):
        engine, music = self.box.work / "j2-engine-audio", self.box.work / "j6-menu-music"
        page = self.box.work / "j7-sound-test"
        engine.mkdir()
        music.mkdir()
        page.mkdir()
        first = self.worker("--name", "j2-engine-audio", "--label", "job=J2", "--cwd", str(engine))
        self.addCleanup(self.hc, "kill", "j2-engine-audio")
        self.addCleanup(self.hc, "kill", "j6-menu-music")
        self.addCleanup(self.hc, "kill", "j7-sound-test")
        self.assertEqual(self.launched(1), [f"claudejj|{engine}|{OPUS_HIGH.split(' ', 1)[1]}"])

        # "Make the Gorse's idle 2 dB louder." The log says J2 owns audio/engine/ at first["address"]. Is that so now?
        self.assertEqual([(t["name"], t["state"], t["cwd"]) for t in self.live("J2")],
                         [("j2-engine-audio", "live", str(engine))])
        seen = self.got("j2-engine-audio")
        self.assertEqual((seen["address"], seen["state"], seen["cwd"], seen["labels"]["job"]),
                         (first["address"], "live", str(engine), "J2"))
        for _ in range(50):  # hc fills in what is really running a moment after the start: the guide's check
            if "foreground" in seen:
                break
            time.sleep(0.2)
            seen = self.got("j2-engine-audio")
        self.assertIn("sleep", seen["foreground"]["argv"])
        # It is live, in its own worktree, on that job: reuse it, by name, with hc send. No second terminal.
        self.assertEqual(self.hc("send", "j2-engine-audio", "J2, a follow-up: the Gorse's idle 2 dB louder.").returncode, 0)
        self.assertEqual(len(self.live("J2")), 1)

        # The next morning the worker is gone. The address and the name in the log still answer, as history.
        self.hc("kill", "j2-engine-audio")
        self.assertEqual(self.got(first["address"])["state"], "finished")
        self.assertEqual(self.got("j2-engine-audio")["state"], "finished")
        self.assertEqual(self.live("J2"), [])
        self.assertEqual([t["state"] for t in self.live("J2", "--all")], ["finished"])

        # Music for the menu: the same role, other paths, so a new job and a new terminal. The person picks the
        # track by ear, so it takes opus-high, which the role starts on without a label.
        second = self.worker("--name", "j6-menu-music", "--label", "job=J6", "--cwd", str(music))
        self.assertNotEqual(second["address"], first["address"])
        self.assertEqual(self.launched(2)[1], f"claudejj|{music}|{OPUS_HIGH.split(' ', 1)[1]}")

        # The sound test page made again is clear work that can be checked, so this one dispatch asks for sonnet-high.
        self.worker("--name", "j7-sound-test", "--label", "job=J7", "--label", "launcher=sonnet-high", "--cwd", str(page))
        self.assertEqual(self.launched(3)[2], f"claudejj|{page}|{SONNET_HIGH.split(' ', 1)[1]}")
        asked = self.got("j7-sound-test")
        self.assertEqual((asked["labels"]["launcher"], asked["state"], asked["cwd"]), ("sonnet-high", "live", str(page)))

        # Even the old name proves nothing: hc gives it to a new terminal, with a new address and another job.
        third = self.worker("--name", "j2-engine-audio", "--label", "job=J9", "--cwd", str(engine))
        again = self.got("j2-engine-audio")
        self.assertEqual((again["address"], again["state"], again["labels"]["job"]), (third["address"], "live", "J9"))
        self.assertNotIn(first["address"], (second["address"], third["address"]))
        self.assertEqual(self.launched(4)[3], f"claudejj|{engine}|{OPUS_HIGH.split(' ', 1)[1]}")  # no label: the usual one
        self.assertEqual(self.live("J2"), [])


if __name__ == "__main__":
    unittest.main()
