#!/usr/bin/env python3
"""Install, check or remove the hivemind worker system for Herdr (hc).

    install.py install --profile profiles/<you>.conf [--dry-run]
    install.py verify [--skip-hc]
    install.py snippet
    install.py lessons
    install.py uninstall [--dry-run] [--records] [--legacy]

It writes only the role templates in hc's template folder and one folder of its
own, records every file in a manifest, and refuses to overwrite or delete a
file it did not write or that has changed since. Stdlib only.

Roles, skills and lessons come from this folder (the ones every project uses)
and from each folder under packs/ (the ones for one kind of project). They are
installed side by side, so a name may be used only once. Of a skill's folder
only SKILL.md is installed, and the files its header names.
"""
from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
NAME = "hivemind"
LEGACY = "gamedev-agent"  # this system's name before it held more than games
MARK = f"managed_by: {NAME}"
PASS_THROUGH = ("ready", "submit", "stop", "paste_gap_ms")
PAGES = ("agent.md", "routing.md", "model-outcomes.md", "docs/stats.md", "docs/planned-jobs.md")
LESSON_LIMIT = 30  # entries in one lessons file. A worker reads every one before it starts, so the list stays short
LESSON_WARN = 24   # from here install says so, to start pruning before the limit stops an install
UNPROVEN = "not yet located"  # an entry whose evidence is someone's word: the first to go when a file is full
SNIPPET = """## Workers

This project uses the hivemind worker system: the root talks with the person, and
one coordinator runs the workers. Before you do either's part, read
`{guide}` and follow it (section 7.17 says who does what).
This file's own rules win wherever the two differ.

If you are the root, you start no worker yourself. When the person has said go,
`{coordinator} start "<what
they authorised, in their words, with its scope and limits>"` starts the
coordinator, or finds the live one. It sends you only what needs the person or
you. Read the rest in the run log whenever a subject is finished here.

Route every message first, with `{routing}`: answer a discussion from this
project's record and dispatch nothing. For an action, the coordinator checks the
run log, `hc ls` and path ownership for a worker that already has it, chooses the
launcher (model and effort) by that page, and schedules or defers each downstream
consumer a handoff lists. It runs independent work side by side, and holds only
the parts that build on an open decision or on another job's unreleased result
(section 6 there).

The project context index is `<its path in this project>`. To make one, copy
`{example}`.

When a job finishes, write its result in the run log. The person sees one card
for each subject: post here only what they must decide or approve, what is ready
to try, a significant problem, and what only they can unblock. Keep listing it
until the person says it is read, in their own words, or has answered what it
asked, or has clearly talked it through with you: then close it yourself with
`coordinator discussed` (section 7.9 of that guide). All the rest is history, in
the log. Reading approves nothing.
After a restart, a compaction or a break, first catch them up from every dated
log (section 7.9 of that guide).

At each handoff, class every lesson a worker proposes as project-only (it goes
into this project's documents), shared (section 10 of that guide: a worker
changes the system's source, then install again and verify) or no change, and
write the outcome in the run log. Workers never edit another repository on
their own."""


class Problem(Exception):
    """Something the user has to fix. Printed without a traceback."""


def targets(env: dict, name: str = NAME) -> tuple[Path, Path]:
    """(hc template folder, our own folder), from HOME and the XDG variables."""
    if not env.get("HOME"):
        raise Problem("HOME is not set, so there is no safe place to install to")
    home = Path(env["HOME"])
    config = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    data = Path(env.get("XDG_DATA_HOME") or home / ".local" / "share")
    return config / "herdr-core" / "templates", data / name


def split_header(text: str, where: str) -> tuple[dict, str]:
    """hc's own format: '---', 'key: value' lines, '---', then the body."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---" or "---" not in [l.strip() for l in lines[1:]]:
        raise Problem(f"{where}: no '---' header")
    end = 1 + [l.strip() for l in lines[1:]].index("---")
    header = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(":")
        if sep:
            header[key.strip()] = value.strip()
    return header, "\n".join(lines[end + 1:]).strip() + "\n"


def names(value: str) -> list[str]:
    return [n.strip() for n in value.split(",") if n.strip()]


def found(kind: str) -> dict[str, Path]:
    """Every role, skill or lessons file by name: this folder's own, then each pack's."""
    pattern, name_of = ("*/SKILL.md", lambda p: p.parent.name) if kind == "skills" else ("*.md", lambda p: p.stem)
    out: dict[str, Path] = {}
    for base in [SRC] + sorted(p for p in (SRC / "packs").glob("*") if p.is_dir()):
        for path in sorted((base / kind).glob(pattern)):
            if name_of(path) in out:
                raise Problem(f"two {kind} are named '{name_of(path)}': {out[name_of(path)].relative_to(SRC)} and "
                              f"{path.relative_to(SRC)}. Rename one")
            out[name_of(path)] = path
    return out


def load_profile(path: Path, home: Path) -> dict:
    if not path.is_file():
        raise Problem(f"profile not found: {path}")
    conf = configparser.ConfigParser(interpolation=None)
    conf.read_string(path.read_text(), source=str(path))
    if not conf.has_section("roles"):
        raise Problem(f"{path}: no [roles] section")
    launchers = {}
    for section in conf.sections():
        if not section.startswith("launcher:"):
            continue
        item = conf[section]
        wrapper = item.get("wrapper", "").strip()
        if not wrapper or not wrapper.replace("-", "").replace("_", "").isalnum():
            raise Problem(f"{path}: [{section}] needs wrapper = <zsh function name>")
        try:
            args = shlex.split(item.get("args", ""))
        except ValueError as err:
            raise Problem(f"{path}: [{section}] args: {err}")
        if any("\n" in arg for arg in args):
            raise Problem(f"{path}: [{section}] args: a line break inside an argument is not supported")
        name = section[len("launcher:"):]
        if not name or not name.replace("-", "").replace("_", "").isalnum():
            raise Problem(f"{path}: [{section}]: a launcher's name may hold only letters, digits, - and _")
        extra = {k: item[k].strip() for k in PASS_THROUGH if k in item}
        launchers[name] = {"wrapper": wrapper, "args": args, "extra": extra}
    for section in conf.sections():
        wrapper = section.partition("usage:")[2]
        if section.startswith("usage:") and wrapper not in {launcher["wrapper"] for launcher in launchers.values()}:
            raise Problem(f"{path}: [{section}]: no launcher has the wrapper '{wrapper}'")
        if section.startswith("usage:") and not conf[section].get("command", "").strip():
            raise Problem(f"{path}: [{section}] needs command = <what prints how much of the week is used>")
    for section in conf.sections():
        wrapper = section.partition("fresh:")[2]
        if not section.startswith("fresh:"):
            continue
        if wrapper not in {launcher["wrapper"] for launcher in launchers.values()}:
            raise Problem(f"{path}: [{section}]: no launcher has the wrapper '{wrapper}'")
        if not conf[section].get("clear", "").strip() or not conf[section].get("sessions", "").strip():
            raise Problem(f"{path}: [{section}] needs clear = <what is typed to empty a conversation> and sessions = <that program's folder>")
        if not conf[section].get("at", "100000").strip().isdigit() or int(conf[section].get("at", "100000")) < 100000:
            raise Problem(f"{path}: [{section}]: at is a number of tokens, 100000 or more")
    forbid = []
    for entry in conf.get("settings", "forbid_cwd", fallback="").split(":"):
        entry = entry.strip()
        if entry:
            if entry == "~" or entry.startswith("~/"):
                entry = str(home) + entry[1:]
            if not os.path.isabs(entry):
                raise Problem(f"{path}: forbid_cwd entry is not an absolute path: {entry}")
            forbid.append(os.path.realpath(entry))
    roles = {role: launcher.strip() for role, launcher in conf["roles"].items()}
    for role, launcher in roles.items():
        if launcher not in launchers:
            raise Problem(f"{path}: role {role} names launcher '{launcher}', which is not defined")
    return {"launchers": launchers, "roles": roles, "forbid": forbid}


def lesson_entries(path: Path) -> list[str]:
    """The rule of each entry in a lessons file, its number first, with ' (unproven)' after one whose evidence was never found."""
    out = []
    for line in path.read_text().splitlines():
        if line.startswith("- **"):
            rule = line[4:].partition("**")[0].strip()
            out.append(rule + (" (unproven)" if UNPROVEN in line else ""))
    return out


def lesson_numbers(path: Path) -> list[str]:
    """What is wrong with the numbers of a lessons file. An entry is `- **<file>-<n> · The rule.**`, and a number is given once:
    the file says which comes next, so that one is not used again after its entry has gone, and counts of the two do not mix."""
    said = re.search(r"^Next number: (\d+)\.$", path.read_text(), re.M)
    if not said:
        return [f"{path.relative_to(SRC)} has no line 'Next number: <n>.' under its title"]
    out, seen = [], set()
    free = max([int(said[1]) - 1, *map(int, re.findall(rf"(?m)^- \*\*{re.escape(path.stem)}-(\d+) · ", path.read_text()))]) + 1
    for rule in lesson_entries(path):
        number = re.match(rf"{re.escape(path.stem)}-([1-9]\d*) · \S", rule)
        if not number:
            out.append(f"{path.relative_to(SRC)}: \"{rule[:40]}\" has no number. Start it with '{path.stem}-{said[1]} · ' and raise 'Next number'")
        elif number[1] in seen:
            out.append(f"{path.relative_to(SRC)}: {path.stem}-{number[1]} is there twice, as when two branches each "
                       f"added one. Give the later one {path.stem}-{free}, and the file 'Next number: {free + 1}.'")
        elif int(number[1]) >= int(said[1]):
            out.append(f"{path.relative_to(SRC)}: {path.stem}-{number[1]} is not below 'Next number: {said[1]}.'. Raise that line")
        seen.add(number[1] if number else None)
    return out


def lesson_files() -> dict[str, Path]:
    return {name: path for name, path in sorted(found("lessons").items()) if name != "README"}


def check_lessons() -> None:
    """A full file takes a new lesson only when one is merged or removed: that is what keeps the list pruned."""
    over = [f"{path.relative_to(SRC)} has {len(lesson_entries(path))}" for path in lesson_files().values()
            if len(lesson_entries(path)) > LESSON_LIMIT]
    if over:
        raise Problem(f"a lessons file holds at most {LESSON_LIMIT} entries: " + "; ".join(over)
                      + f". Merge two entries or remove one in the same commit ('{Path(__file__).name} lessons' "
                        "lists them; the guide, section 10, says which goes first)")
    if unnumbered := [fault for path in lesson_files().values() for fault in lesson_numbers(path)]:
        raise Problem("every lesson has a number of its own, by which handoffs name it: " + "; ".join(unnumbered))


def lesson_warnings() -> list[str]:
    return [f"warning: {path.relative_to(SRC)} has {len(lesson_entries(path))} of {LESSON_LIMIT} entries. "
            f"Prune it before it is full ('{Path(__file__).name} lessons' lists them)"
            for path in lesson_files().values() if len(lesson_entries(path)) >= LESSON_WARN]


def render_role(source: Path, profile: dict, templates: Path, data: Path) -> str:
    role = source.stem
    header, body = split_header(source.read_text(), str(source))
    if role not in profile["roles"]:
        raise Problem(f"the profile gives no launcher for role '{role}'; add it under [roles]")
    launcher = profile["launchers"][profile["roles"][role]]
    command = shlex.join([str(data / "bin" / "launch"), launcher["wrapper"]] + launcher["args"])
    out = ["---", f"description: {header.get('description', '')}", f"command: {command}", MARK]
    out += [f"{key}: {value}" for key, value in launcher["extra"].items()]
    out += ["---", body]
    protocol = SRC / "protocol" / (header.get("protocol", "worker") + ".md")
    if not protocol.is_file():
        raise Problem(f"{source}: unknown protocol '{header.get('protocol')}'")
    out.append(protocol.read_text().strip() + "\n")
    skills = names(header.get("skills", ""))
    if skills:
        out.append("## Skills: read one when its line fits what you are doing\n")
        known = found("skills")
        for skill in skills:
            if skill not in known:
                raise Problem(f"{source}: unknown skill '{skill}'")
            skill_file = known[skill]
            about = split_header(skill_file.read_text(), str(skill_file))[0].get("description", "")
            out.append(f"- `{data / 'skills' / skill / 'SKILL.md'}`: {about}")
        out.append("")
    lessons = names(header.get("lessons", ""))
    if lessons:
        out.append("## Lessons: read these before you start\n")
        out.append("Rules of thumb from earlier jobs. The project's own rules win. "
                   "Propose new ones in your handoff; do not edit these files.\n")
        known = found("lessons")
        for lesson in lessons:
            if lesson not in known:
                raise Problem(f"{source}: unknown lessons file '{lesson}'")
            out.append(f"- `{data / 'lessons' / (lesson + '.md')}`")
        out.append("")
    text = "\n".join(out)
    for word, place in {"{guide}": str(data / "agent.md"), "{routing}": str(data / "routing.md"), "{this}": str(templates / source.name),
                        "{coordinator}": shlex.quote(str(data / "bin" / "coordinator")),
                        "{heavy}": shlex.quote(str(data / "bin" / "heavy"))}.items():
        text = text.replace(word, place)
    return text


def check_directory(roles: dict[str, list[str]]) -> None:
    """routing.md's directory must give every role one line, with the skills its header lists."""
    rows, inside = {}, False
    for line in (SRC / "routing.md").read_text().splitlines():
        if line.startswith("## "):
            inside = "directory" in line.lower()
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if inside and line.lstrip().startswith("|") and len(cells) == 3 and cells[1].startswith("`"):
            rows[cells[1].strip("`")] = [] if cells[2] == "none" else names(cells[2])
    wrong = [f"role '{role}' has no line" for role in roles if role not in rows]
    wrong += [f"it lists '{role}', but there is no role file {role}.md" for role in rows if role not in roles]
    wrong += [f"role '{role}': it lists skills {', '.join(rows[role]) or 'none'}, the role file has "
              f"{', '.join(skills) or 'none'}" for role, skills in roles.items()
              if role in rows and sorted(rows[role]) != sorted(skills)]
    if wrong:
        raise Problem("the directory in routing.md does not match the role files: " + "; ".join(wrong)
                      + ". Correct the table (routing.md, section 4) and install again")


def skill_files(skill_file: Path) -> dict[str, Path]:
    """SKILL.md and each file its header names (`files: one.py, two.md`). Nothing else in the folder is installed, so
    a cache, a stray or a link never is. Naming one that is not a plain file right there stops the install."""
    out = {skill_file.name: skill_file}
    for name in names(split_header(skill_file.read_text(), str(skill_file))[0].get("files", "")):
        path = skill_file.parent / name
        if name != Path(name).name or name.startswith(".") or not path.is_file() or path.resolve() != path:
            raise Problem(f"{skill_file.relative_to(SRC)}: its header names the file '{name}', which is not a plain file "
                          "in that folder. Links, hidden files and subfolders are not installed")
        out[name] = path
    return out


def build(profile_path: Path, env: dict) -> dict[Path, tuple[bytes, int]]:
    """Every file an install writes: path -> (content, mode)."""
    templates, data = targets(env)
    profile = load_profile(profile_path, Path(env["HOME"]))
    sources = [path for _name, path in sorted(found("roles").items())]
    known = {s.stem for s in sources}
    for role in profile["roles"]:
        if role not in known:
            raise Problem(f"the profile names role '{role}', but there is no role file {role}.md")
    check_lessons()
    check_directory({s.stem: names(split_header(s.read_text(), str(s))[0].get("skills", "")) for s in sources})
    plan = {}
    for source in sources:
        plan[templates / source.name] = (render_role(source, profile, templates, data).encode(), 0o644)
        protocol = split_header(source.read_text(), str(source))[0].get("protocol", "worker")
        plan[data / "roles" / source.stem] = (f"{protocol}\n".encode(), 0o644)  # how bin/coordinator tells a worker from a root
    for module in ("hm_stats.py", "hm_sessions.py", "hm_jobs.py"):  # before the scripts that need them: a coordinator may be at work
        plan[data / "bin" / module] = ((SRC / "bin" / module).read_bytes(), 0o644)
    for script in ("launch", "coordinator", "heavy"):
        plan[data / "bin" / script] = ((SRC / "bin" / script).read_bytes(), 0o755)
    for name, launcher in profile["launchers"].items():  # one word a line: what launch reads for a launcher label
        plan[data / "launchers" / name] = (("\n".join([launcher["wrapper"]] + launcher["args"]) + "\n").encode(), 0o644)
    for kept in [SRC / page for page in PAGES] + sorted((SRC / "examples").glob("*.md")):
        plan[data / kept.relative_to(SRC)] = (kept.read_bytes(), 0o644)
    for skill, path in found("skills").items():  # packs are installed side by side with this folder's own
        for name, source in skill_files(path).items():
            plan[data / "skills" / skill / name] = (source.read_bytes(), 0o644)
    for lesson, path in found("lessons").items():
        plan[data / "lessons" / f"{lesson}.md"] = (path.read_bytes(), 0o644)
    plan[data / "profile.conf"] = (profile_path.read_bytes(), 0o644)
    if profile["forbid"]:
        plan[data / "forbid-cwd"] = (("\n".join(profile["forbid"]) + "\n").encode(), 0o644)
    return plan


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def read_manifest(data: Path) -> dict:
    path = data / "manifest.json"
    if not path.is_file():
        return {"files": {}, "created_dirs": []}
    try:
        manifest = json.loads(path.read_text())
        manifest["files"], manifest["created_dirs"]
    except (ValueError, KeyError, TypeError):
        raise Problem(f"{path} is unreadable, so nothing was touched. Restore it or remove the install by hand")
    return manifest


def state(path: Path, manifest: dict) -> str:
    """absent, ours (as we wrote it) or foreign (not ours, or changed since)."""
    if not path.exists() and not path.is_symlink():
        return "absent"
    if path.is_symlink() or not path.is_file():
        return "foreign"
    return "ours" if manifest["files"].get(str(path)) == digest(path.read_bytes()) else "foreign"


def source_git(*args: str) -> str | None:
    """A fact about the checkout this folder is in, or None if it is not in one."""
    try:
        done = subprocess.run(["git", "-C", str(SRC), *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None


def source_repo() -> str | None:
    """The repository this checkout belongs to: where to look if a worktree it was installed from is removed."""
    common = source_git("rev-parse", "--git-common-dir")
    if not common:
        return None
    common_dir = (SRC / common).resolve()
    return str(common_dir.parent if common_dir.name == ".git" else common_dir)


def install(args, env: dict) -> int:
    templates, data = targets(env)
    plan = build(Path(args.profile).resolve(), env)
    manifest = read_manifest(data)
    actions, conflicts = [], []
    for path, (content, _mode) in plan.items():
        now = state(path, manifest)
        if now == "absent":
            actions.append(("create", path))
        elif path.is_file() and not path.is_symlink() and digest(path.read_bytes()) == digest(content):
            actions.append(("same", path))
        elif now == "ours":
            actions.append(("update", path))
        else:
            conflicts.append(path)
    if conflicts:
        for path in conflicts:
            print(f"conflict: {path} exists and was not written by {NAME}, or has changed since", file=sys.stderr)
        if (targets(env, LEGACY)[1] / "manifest.json").is_file():
            raise Problem(f"nothing was written. An install under this system's old name, {LEGACY}, is still here: "
                          f"remove it with '{Path(__file__).name} uninstall --legacy', then run install again")
        raise Problem("nothing was written. Move those files aside, or rename the role, and run install again")
    stale = [Path(p) for p in manifest["files"] if Path(p) not in plan]
    for path in stale:
        actions.append(("remove" if state(path, manifest) == "ours" else "leave", path))
    for verb, path in actions:
        if verb != "same":
            print(f"{'would ' if args.dry_run else ''}{verb}: {path}")
    for warning in lesson_warnings():
        print(warning)
    if args.dry_run:
        print("dry run: nothing was written")
        return 0
    created = set(manifest["created_dirs"])
    for folder in (templates.parent, templates):
        if not folder.exists():
            created.add(str(folder))
    for path, (content, mode) in plan.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + f".{NAME}-tmp")
        temp.write_bytes(content)
        temp.chmod(mode)
        os.replace(temp, path)
    for verb, path in actions:
        if verb == "remove":
            path.unlink()
    record = {
        "version": 1,
        "source": str(SRC),
        "source_commit": source_git("rev-parse", "HEAD"),
        "source_remote": source_git("remote", "get-url", "origin"),
        "source_branch": source_git("branch", "--show-current"),
        "source_repo": source_repo(),
        "profile": str(Path(args.profile).resolve()),
        "created_dirs": sorted(created),
        "files": {str(path): digest(content) for path, (content, _mode) in plan.items()},
    }
    (data / "manifest.json").write_text(json.dumps(record, indent=2) + "\n")
    changed = sum(1 for verb, _ in actions if verb != "same")
    print(f"installed {len(plan)} files ({changed} changed): templates in {templates}, the rest in {data}")
    print(f"next: {Path(__file__).name} verify")
    return 0


def jobs_module():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(SRC / "bin"))
    import hm_jobs
    return hm_jobs


def leave_projects(data: Path, env: dict, dry_run: bool) -> None:
    """Takes the scope guard out of every repository that the coordinator put it in: the hook, if it is as it was written and calls
    this install, and the scope file of each worktree."""
    hm, helper = jobs_module(), str(data / "bin" / "coordinator")
    for note in sorted(hm.state_home(env).glob(f"*/{hm.GIT_FOLDER}")):
        try:
            common = Path(note.read_text().strip())
            hook = common / "hooks" / "pre-commit"
            gone = hm.guards(common)
            if hook.is_file() and helper in (text := hook.read_text(errors="replace")):
                if hm.our_hook(text):
                    gone.append(hook)
                else:
                    print(f"left in place, and it lets every commit through now: {hook} is the project's own, with a line that names {helper}")
            for path in gone:
                print(f"{'would remove' if dry_run else 'removed'}: {path}")
                if not dry_run:
                    path.unlink()
            if not dry_run:
                note.unlink()
        except (OSError, ValueError) as why:
            print(f"left in place, and it lets every commit through now: the scope guard of the repository in {note} ({why})")


def leave_records(env: dict, remove: bool, dry_run: bool) -> None:
    """The jobs' records, the letters and the marks for the statistics are somebody's work, like the run logs. They go only when they are asked to."""
    home = jobs_module().state_home(env)
    if not home.is_dir():
        return
    jobs, unread = len(list(home.glob("*/jobs/J*.json"))), len(list(home.glob("mail/*/new/*.json")))
    marks = len(list(home.glob("stats/*")))
    what = f"{home}, with the records of {jobs} job(s), {unread} letter(s) that nobody has read and the correction marks of {marks} project(s)"
    if not remove:
        print(f"kept: {what}. To remove that too: {Path(__file__).name} uninstall --records")
        return
    print(f"{'would remove' if dry_run else 'removed'}: {what}")
    if not dry_run:
        shutil.rmtree(home)


def uninstall(args, env: dict) -> int:
    if args.legacy:
        return remove_files(args, env)
    leave_projects(targets(env)[1], env, args.dry_run)
    done = remove_files(args, env)
    leave_records(env, args.records, args.dry_run)
    return done


def remove_files(args, env: dict) -> int:
    templates, data = targets(env, LEGACY if args.legacy else NAME)
    manifest = read_manifest(data)
    if not manifest["files"]:
        print("nothing is installed")
        return 0
    kept = 0
    for name in manifest["files"]:
        path = Path(name)
        now = state(path, manifest)
        if now == "absent":
            continue
        if now == "foreign":
            kept += 1
            print(f"left in place (changed since install): {path}")
            continue
        print(f"{'would remove' if args.dry_run else 'removed'}: {path}")
        if not args.dry_run:
            path.unlink()
    if args.dry_run:
        print("dry run: nothing was removed")
        return 0
    (data / "manifest.json").unlink()
    ours = sorted((p for p in data.rglob("*") if p.is_dir()), reverse=True) + [data]
    for folder in ours + [Path(p) for p in sorted(manifest["created_dirs"], reverse=True)]:
        try:
            folder.rmdir()  # only ever removes an empty folder
        except OSError:
            pass
    print("uninstalled" + (f"; {kept} changed file(s) left in place" if kept else ""))
    return 0


def wrapper_is_function(wrapper: str, env: dict) -> bool:
    if not shutil.which("zsh", path=env.get("PATH")):
        raise Problem("zsh not found; the wrappers are zsh functions")
    done = subprocess.run(["zsh", "-ic", 'whence -w -- "$1"', f"{NAME}-verify", wrapper],
                          capture_output=True, text=True, env=env, timeout=60,
                          stdin=subprocess.DEVNULL)
    return f"{wrapper}: function" in done.stdout.splitlines()


def verify(args, env: dict) -> int:
    templates, data = targets(env)
    manifest = read_manifest(data)
    if not manifest["files"]:
        raise Problem(f"not installed: no manifest in {data}")
    faults = []
    for name in manifest["files"]:
        now = state(Path(name), manifest)
        if now != "ours":
            faults.append(f"{'missing' if now == 'absent' else 'changed since install'}: {name}")
    source = manifest.get("source")
    if source and (Path(source) / "install.py").is_file():
        print(f"ok: source checkout {source}")
    else:
        repo = manifest.get("source_repo")
        print(f"warning: the source checkout {source} is gone."
              + (f" Its repository is {repo}." if repo and Path(repo).exists() else "")
              + " Install again from a checkout that will stay (the guide, section 10)")
    profile = load_profile(data / "profile.conf", Path(env["HOME"]))
    usual = {}
    for role, launcher in profile["roles"].items():
        usual.setdefault(launcher, []).append(role)
    for name, launcher in profile["launchers"].items():
        print(f"launcher {name}: {shlex.join([launcher['wrapper']] + launcher['args'])}"
              f" (usual for: {', '.join(sorted(usual.get(name, []))) or 'no role; by label only'})")
    for wrapper in sorted({l["wrapper"] for l in profile["launchers"].values()}):
        if wrapper_is_function(wrapper, env):
            print(f"ok: {wrapper} is a function in interactive zsh")
        else:
            faults.append(f"{wrapper} is not a function in interactive zsh: roles using it will refuse to start")
    roles = sorted(Path(p).stem for p in manifest["files"] if Path(p).parent == templates)
    if args.skip_hc:
        print("skipped: hc templates")
    elif not shutil.which("hc", path=env.get("PATH")):
        faults.append("hc not found on PATH")
    else:
        done = subprocess.run(["hc", "templates", "--json"], capture_output=True, text=True,
                              env=env, timeout=60, stdin=subprocess.DEVNULL)
        try:
            listed = {t["name"]: t for t in json.loads(done.stdout)["templates"]}
        except (ValueError, KeyError, TypeError):
            listed = None
            faults.append(f"hc templates failed: {(done.stderr or done.stdout).strip()[:200]}")
        for role in roles if listed is not None else []:
            if role not in listed:
                faults.append(f"hc does not list template {role}")
            elif str(data / "bin" / "launch") not in listed[role].get("command", ""):
                faults.append(f"hc lists {role}, but with another command")
            else:
                print(f"ok: hc lists {role}")
        asked = subprocess.run(["python3", "-I", "-B", str(data / "bin" / "coordinator"), "status", "--project", str(data)],
                               capture_output=True, text=True, env=env, timeout=60, stdin=subprocess.DEVNULL)
        if asked.returncode:
            faults.append(f"bin/launch would start nothing: {asked.stderr.strip().removeprefix('hivemind coordinator: ')[:200]}")
        else:
            print("ok: hc answers bin/launch, which asks it who starts a worker")
    for fault in faults:
        print(f"FAULT: {fault}", file=sys.stderr)
    print(f"{len(manifest['files'])} files, {len(roles)} roles, {len(faults)} fault(s)")
    return 1 if faults else 0


def snippet(args, env: dict) -> int:
    data = targets(env)[1]
    if not (data / "agent.md").is_file():
        raise Problem(f"not installed: {data / 'agent.md'} is missing")
    print(SNIPPET.format(guide=data / "agent.md", routing=data / "routing.md", coordinator=data / "bin" / "coordinator",
                         example=data / "examples" / "project-context.md"))
    return 0


def lessons(args, env: dict) -> int:
    """Every lessons file in the source: how full it is, and its entries, newest first."""
    for name, path in lesson_files().items():
        entries = lesson_entries(path)
        full = ("  FULL: the next lesson needs one merged or removed" if len(entries) >= LESSON_LIMIT
                else "  NEARLY FULL: prune it now" if len(entries) >= LESSON_WARN else "")
        print(f"{name}: {len(entries)} of {LESSON_LIMIT} ({path.relative_to(SRC)}){full}")
        for rule in entries:
            print(f"  {rule}")
        print("  " + next((line for line in path.read_text().splitlines() if line.startswith("Next number:")), "Next number: missing"))
    return 0


def main(argv: list[str] | None = None, env: dict | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="action", required=True)
    one = sub.add_parser("install", help="write the templates and their resources")
    one.add_argument("--profile", required=True, help="launcher profile to install with (no default)")
    one.add_argument("--dry-run", action="store_true", help="say what would change; write nothing")
    two = sub.add_parser("verify", help="check the installed files, the wrappers and hc's own listing")
    two.add_argument("--skip-hc", action="store_true", help="do not ask hc for its template list")
    sub.add_parser("snippet", help="print the lines to add to a project's AGENTS.md or CLAUDE.md")
    sub.add_parser("lessons", help="list every lessons file in the source, how full it is and its entries")
    four = sub.add_parser("uninstall", help="remove exactly what install wrote")
    four.add_argument("--dry-run", action="store_true", help="say what would be removed; remove nothing")
    four.add_argument("--records", action="store_true", help="remove the jobs' records, the kept letters and the correction marks too")
    four.add_argument("--legacy", action="store_true", help=f"remove an install made under the old name, {LEGACY}")
    args = parser.parse_args(argv)
    try:
        return {"install": install, "verify": verify, "snippet": snippet, "lessons": lessons,
                "uninstall": uninstall}[args.action](args, dict(os.environ if env is None else env))
    except Problem as problem:
        print(f"{NAME}: {problem}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
